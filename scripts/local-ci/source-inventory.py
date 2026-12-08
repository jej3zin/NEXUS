#!/usr/bin/env python3
"""Advisory source inventory of a trusted local Git repository, not execution.

Run this reviewed script with Python -I -B. No access to managed state,
network, model, working-tree files, or mutation of repository references.
The repository must itself be trusted (including Git metadata/object store).
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import warnings

MAX_FILES = 32
MAX_FILE = 64 * 1024
MAX_TOTAL = 512 * 1024
MAX_FINDINGS = 32
MAX_PROPOSALS = 8
SHA = re.compile(r"[0-9a-f]{40}")
PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")
PREFIXES = ("apps/backend/nexus/", "apps/desktop/src/",
            "apps/desktop/src-tauri/src/", "scripts/local-ci/")
EXTENSIONS = {".py", ".ts", ".tsx", ".rs"}


def selection(paths):
    if (not isinstance(paths, (list, tuple)) or not 1 <= len(paths) <= MAX_FILES):
        raise ValueError("Select one to 32 source paths")
    for path in paths:
        if (not isinstance(path, str) or len(path) > 240 or not PATH.fullmatch(path)
                or not path.startswith(PREFIXES) or Path(path).suffix not in EXTENSIONS):
            raise ValueError("Unsupported source path")
    if len(set(paths)) != len(paths):
        raise ValueError("Duplicate source path")
    return tuple(sorted(paths))


def git(repo, *args, maximum=4096):
    # Fixed read-only plumbing only; disable external transport, replacement
    # objects and ambient configuration. This is not a sandbox for hostile
    # repository metadata. Bound reads before allocating the full output.
    with subprocess.Popen(
        ["/usr/bin/git", "--no-pager", "--no-replace-objects", "--literal-pathspecs",
         "-C", str(repo), "-c", "core.hooksPath=/dev/null",
         "-c", "core.fsmonitor=false", "-c", "protocol.allow=never", *args],
        env={"PATH":"/usr/bin:/bin", "HOME":"/nonexistent", "LC_ALL":"C",
             "GIT_CONFIG_NOSYSTEM":"1", "GIT_CONFIG_GLOBAL":"/dev/null",
             "GIT_NO_LAZY_FETCH":"1", "GIT_ALLOW_PROTOCOL":""},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as proc:
        # The output cap must apply even when Git reports an unexpected blob.
        # Use a nonblocking pipe plus an absolute deadline rather than a
        # blocking read followed by wait(timeout).
        import selectors
        import time
        deadline = time.monotonic() + 10
        data = bytearray()
        try:
            os.set_blocking(proc.stdout.fileno(), False)
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError("Git inventory deadline")
                    try:
                        chunk = os.read(proc.stdout.fileno(), min(16384, maximum+1-len(data)))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > maximum:
                        raise ValueError("Git inventory output exceeds limit")
            if proc.wait(timeout=max(0.001, deadline-time.monotonic())) != 0:
                raise ValueError("Git inventory read failed")
            if time.monotonic() > deadline:
                raise TimeoutError("Git inventory deadline")
            return bytes(data)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2)


def blob(repo, commit, path, remaining):
    entry = git(repo, "ls-tree", "-z", commit, "--", path)
    match = re.fullmatch(rb"100644 blob ([0-9a-f]{40})\t([^\x00]+)\x00", entry)
    if not match or match[2] != path.encode("ascii"):
        raise ValueError("Expected exact ordinary source blob")
    oid = match[1].decode("ascii")
    size_text = git(repo, "cat-file", "-s", oid, maximum=32)
    if not re.fullmatch(rb"(?:0|[1-9][0-9]{0,9})\n", size_text):
        raise ValueError("Invalid blob size")
    size = int(size_text)
    if size > min(MAX_FILE, remaining):
        raise ValueError("Source inventory byte budget exceeded")
    data = git(repo, "cat-file", "blob", oid, maximum=size)
    header = ("blob %d\0" % size).encode("ascii")
    if len(data) != size or hashlib.sha1(header+data, usedforsecurity=False).hexdigest() != oid:
        raise ValueError("Source blob identity mismatch")
    return oid, data


# Fixed advisory rules. No source excerpts, inferred exploitability, execution
# or repair authority. Names are syntactic, not resolved through imports.
RULES = {
    "PY_SYNTAX": ("error", "Review Python syntax and compile-time scope."),
    "PY_ENCODING": ("error", "Review UTF-8 encoding."),
    "PY_NUL": ("error", "Review unexpected NUL bytes."),
    "PY_ANALYSIS_LIMIT": ("review", "Review source within analysis capacity."),
    "PY_MUTABLE_DEFAULT": ("review", "Review shared mutable defaults; consider per-call initialization."),
    "PY_BARE_EXCEPT": ("review", "Review exception scope and explicit interruption handling."),
    "PY_SILENT_HANDLER": ("review", "Review whether ignoring a broad exception hides a failure."),
    "PY_LITERAL_SHELL": ("review", "Review shell invocation; prefer fixed argument vectors when possible."),
}

def finding(rule, line):
    severity, recommendation = RULES[rule]
    return {"rule":rule, "severity":severity, "line":line,
            "recommendation":recommendation}


def diagnose_tree(tree):
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in (*node.args.defaults, *node.args.kw_defaults):
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    findings.append(finding("PY_MUTABLE_DEFAULT", default.lineno))
        elif isinstance(node, ast.ExceptHandler):
            if node.type is None:
                findings.append(finding("PY_BARE_EXCEPT", node.lineno))
            broad = node.type is None or (isinstance(node.type, ast.Name)
                                          and node.type.id in {"Exception","BaseException"})
            silent = all(isinstance(n, ast.Pass) or
                         (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
                          and n.value.value is Ellipsis) for n in node.body)
            if broad and silent:
                findings.append(finding("PY_SILENT_HANDLER", node.lineno))
        elif isinstance(node, ast.Call):
            func = node.func
            if (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                    and func.value.id == "subprocess"
                    and func.attr in {"run","Popen","call","check_call","check_output"}
                    and any(k.arg=="shell" and isinstance(k.value,ast.Constant)
                            and k.value.value is True for k in node.keywords)):
                findings.append(finding("PY_LITERAL_SHELL", node.lineno))
    # Deterministic, deduplicated locations, bounded publication.
    unique = {(f["line"],f["rule"]):f for f in findings}
    ordered = [unique[k] for k in sorted(unique)]
    return ordered[:MAX_FINDINGS], len(ordered)


def describe(path, oid, data, *, diagnose=False):
    result = {"path":path, "git_blob":oid, "sha256":hashlib.sha256(data).hexdigest(),
              "bytes":len(data), "lines":len(data.splitlines()), "status":"text_only"}
    def attach(findings, count, coverage):
        if diagnose:
            result.update(diagnostic_coverage=coverage, findings=findings,
                          finding_count=count, findings_truncated=count>len(findings))
        return result

    try:
        source = data.decode("utf-8")
    except UnicodeDecodeError:
        result["status"] = "invalid_encoding"
        return attach([finding("PY_ENCODING",None)],1,"text")
    if "\0" in source:
        result["status"] = "invalid_text"
        return attach([finding("PY_NUL",None)],1,"text")
    if not path.endswith(".py"):
        return attach([],0,"text_only")
    try:
        tree = ast.parse(source, filename=path)
        if diagnose:
            # AST parsing alone misses context errors such as top-level return.
            # Compile and discard; do not execute, import or write bytecode.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                compile(tree, path, "exec", dont_inherit=True)
    except SyntaxError as error:
        result["status"] = "invalid_syntax"
        return attach([finding("PY_SYNTAX",error.lineno)],1,"python")
    except ValueError:
        result["status"] = "invalid_syntax"
        return attach([finding("PY_SYNTAX",None)],1,"python")
    except RecursionError:
        result["status"] = "analysis_limit"
        return attach([finding("PY_ANALYSIS_LIMIT",None)],1,"python")
    result.update(status="parsed",
                  top_level_functions=sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) for n in tree.body),
                  top_level_classes=sum(isinstance(n,ast.ClassDef) for n in tree.body),
                  top_level_imports=sum(isinstance(n,(ast.Import,ast.ImportFrom)) for n in tree.body))
    if diagnose:
        findings, count = diagnose_tree(tree)
        return attach(findings,count,"python")
    return result

def review_proposals(path, data, row):
    """Review-only independent edits; never write, execute or combine them."""
    proposals = []
    if row["status"] != "parsed" or row["diagnostic_coverage"] != "python":
        return proposals
    # Restrict the concrete edit to a standalone ASCII pass statement in a
    # single-statement explicitly named Exception handler. No guessed fix
    # for syntax errors, shell calls, defaults, or bare handlers.
    if b"\r" in data:
        return proposals
    tree = ast.parse(data.decode("utf-8"), filename=path)
    lines = data.split(b"\n")
    targets = {f["line"] for f in row["findings"] if f["rule"] == "PY_SILENT_HANDLER"}
    for node in sorted((n for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler)),
                       key=lambda n: (n.lineno,n.col_offset)):
        if (node.lineno not in targets or not isinstance(node.type,ast.Name)
                or node.type.id != "Exception" or len(node.body) != 1
                or not isinstance(node.body[0],ast.Pass)):
            continue
        stmt = node.body[0]
        if stmt.lineno <= node.lineno or stmt.end_lineno != stmt.lineno:
            continue
        old_line = lines[stmt.lineno-1]
        if not re.fullmatch(rb"[ \t]+pass[ \t]*",old_line):
            continue
        start, end = stmt.col_offset, stmt.end_col_offset
        if old_line[start:end] != b"pass" or end-start != 4:
            continue
        changed = list(lines)
        changed[stmt.lineno-1] = old_line[:start]+b"raise"+old_line[end:]
        candidate = b"\n".join(changed)
        # Validate the exact proposed bytes, not a reconstructed patch.
        # Compilation alone is not behavioral validation.
        checked = describe(path,row["git_blob"],candidate,diagnose=True)
        if (checked["status"] != "parsed" or checked["findings_truncated"]
                or row["findings_truncated"]
                or {(f["line"],f["rule"]) for f in checked["findings"]}
                   != {(f["line"],f["rule"]) for f in row["findings"]}
                       - {(node.lineno,"PY_SILENT_HANDLER")}):
            continue
        proposal = {
            "rule":"PY_SILENT_HANDLER", "finding_line":node.lineno,
            "path":path, "base_git_blob":row["git_blob"],
            "base_sha256":row["sha256"],
            "candidate_sha256":hashlib.sha256(candidate).hexdigest(),
            "edit":{"line":stmt.lineno,"byte_column":start,"old":"pass","new":"raise"},
            "validation":"compiled_and_target_rule_removed",
            "behavior_change":True,
            "review":"Propagates the caught exception instead of ignoring it. Confirm the intended caller and recovery behavior.",
            "approval_required":True,"execution_allowed":False,
        }
        proposal["proposal_sha256"] = hashlib.sha256(
            json.dumps(proposal,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
        ).hexdigest()
        proposals.append(proposal)
        if len(proposals) >= MAX_PROPOSALS:
            break
    return proposals


def inventory(repo, commit, paths, *, confirmed=False, diagnose=False, propose=False):
    if confirmed is not True:
        raise PermissionError("Explicit inspection confirmation required")
    if type(diagnose) is not bool or type(propose) is not bool:
        raise ValueError("Invalid diagnostic option")
    if propose and not diagnose:
        raise ValueError("Proposals require diagnostics")
    paths = selection(paths)
    if not isinstance(commit,str) or not SHA.fullmatch(commit):
        raise ValueError("Exact commit SHA required")
    repo = Path(repo)
    if not repo.is_absolute() or repo.resolve(strict=True) != repo or not repo.is_dir():
        raise ValueError("Canonical trusted local repository required")
    if git(repo,"cat-file","-t",commit) != b"commit\n":
        raise ValueError("Expected exact commit object")
    records = []
    total = 0
    for path in paths:
        oid, data = blob(repo, commit, path, MAX_TOTAL-total)
        total += len(data)
        row = describe(path, oid, data, diagnose=diagnose)
        if propose:
            row["proposals"] = review_proposals(path,data,row)
            covered = {(p["finding_line"],p["rule"]) for p in row["proposals"]}
            row["manual_review_count"] = row["finding_count"] - len(covered)
        records.append(row)
    report = {"version":1,"commit":commit,"files":records,"total_bytes":total,
            "parsed":sum(r["status"]=="parsed" for r in records),
            "text_only":sum(r["status"]=="text_only" for r in records),
            "requires_review":sum(r["status"] not in {"parsed","text_only"} for r in records),
            "execution_performed":False,"integration_allowed":False}
    if diagnose:
        report.update(diagnostic_version=1,
                      finding_count=sum(r["finding_count"] for r in records),
                      files_with_findings=sum(r["finding_count"]>0 for r in records),
                      repair_authorized=False)
    if propose:
        report.update(proposal_version=1,
                      proposal_count=sum(len(r["proposals"]) for r in records),
                      manual_review_count=sum(r["manual_review_count"] for r in records),
                      proposals_independent=True, candidate_written=False)
    return report



def verify_candidate(repo, commit, candidate, path, proposal_sha256, *, confirmed=False):
    """Verify one externally prepared candidate, not its functional correctness.

    No source execution, checkout, commit creation, or authority transfer.
    """
    if confirmed is not True:
        raise PermissionError("Explicit candidate inspection confirmation required")
    if (not isinstance(candidate, str) or not SHA.fullmatch(candidate)
            or candidate == commit or not isinstance(proposal_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", proposal_sha256)):
        raise ValueError("Exact candidate and proposal identities required")
    report = inventory(repo, commit, [path], confirmed=True, diagnose=True, propose=True)
    row = report["files"][0]
    matches = [p for p in row["proposals"] if p["proposal_sha256"] == proposal_sha256]
    if len(matches) != 1:
        raise ValueError("Proposal not reproduced from exact base")
    proposal = matches[0]
    repo = Path(repo)
    if git(repo, "cat-file", "-t", candidate) != b"commit\n":
        raise ValueError("Expected exact candidate commit")
    # Read the actual commit header, not ancestry rewritten by a graft or
    # a shallow boundary. Only a single direct parent is accepted.
    raw = git(repo, "cat-file", "commit", candidate, maximum=64*1024)
    header, separator, _ = raw.partition(b"\n\n")
    if not separator or [line for line in header.split(b"\n") if line.startswith(b"parent ")] != [b"parent "+commit.encode("ascii")]:
        raise ValueError("Candidate must have exactly the approved base as parent")
    # Compare complete trees, including modes and paths outside the selected
    # scope. No rename detection, external diff or working-tree influence.
    changed = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r",
                  "-z", "--no-renames", "--no-ext-diff", commit, candidate, "--",
                  maximum=4096)
    if changed != path.encode("ascii")+b"\0":
        raise ValueError("Candidate changes outside the single proposed path")
    oid, data = blob(repo, commit, path, MAX_FILE)
    if oid != proposal["base_git_blob"] or hashlib.sha256(data).hexdigest() != proposal["base_sha256"]:
        raise ValueError("Base source identity changed")
    edit = proposal["edit"]
    lines = data.split(b"\n")
    line = lines[edit["line"]-1]
    column = edit["byte_column"]
    if line[column:column+4] != b"pass":
        raise ValueError("Base token changed")
    lines[edit["line"]-1] = line[:column]+b"raise"+line[column+4:]
    expected = b"\n".join(lines)
    candidate_oid, actual = blob(repo, candidate, path, MAX_FILE)
    if actual != expected or hashlib.sha256(actual).hexdigest() != proposal["candidate_sha256"]:
        raise ValueError("Candidate bytes do not match the proposed edit")
    return {"version":1, "state":"exact_candidate_verified",
            "base_commit":commit, "candidate_commit":candidate, "path":path,
            "proposal_sha256":proposal_sha256, "candidate_git_blob":candidate_oid,
            "candidate_sha256":proposal["candidate_sha256"],
            "functional_validation":"not_performed",
            "execution_performed":False, "repair_authorized":False,
            "integration_allowed":False, "candidate_written":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--paths",nargs="+",required=True)
    parser.add_argument("--confirm-inspection",action="store_true")
    parser.add_argument("--diagnose",action="store_true",help="Fixed advisory Python diagnostics")
    parser.add_argument("--propose",action="store_true",help="Review-only independent edit proposals")
    parser.add_argument("--verify-candidate",help="Exact externally prepared single-parent candidate commit")
    parser.add_argument("--proposal-sha256",help="Exact reproduced proposal digest")
    args = parser.parse_args()
    try:
        if os.getuid()==0 or not sys.flags.isolated:
            raise PermissionError("Normal-user isolated Python required")
        if args.verify_candidate is not None or args.proposal_sha256 is not None:
            if len(args.paths) != 1 or args.diagnose or args.propose:
                raise ValueError("Candidate verification requires one path and no diagnostic flags")
            result = verify_candidate(args.repo,args.commit,args.verify_candidate,args.paths[0],
                                      args.proposal_sha256,confirmed=args.confirm_inspection)
        else:
            result = inventory(args.repo,args.commit,args.paths,confirmed=args.confirm_inspection,diagnose=args.diagnose,propose=args.propose)
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        return 0
    except (ValueError,PermissionError,OSError,subprocess.SubprocessError) as error:
        print(json.dumps({"state":"blocked","error":str(error)[:256],
                          "integration_allowed":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
