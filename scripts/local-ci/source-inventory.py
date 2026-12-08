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

MAX_FILES = 32
MAX_FILE = 64 * 1024
MAX_TOTAL = 512 * 1024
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


def describe(path, oid, data):
    result = {"path":path, "git_blob":oid, "sha256":hashlib.sha256(data).hexdigest(),
              "bytes":len(data), "lines":len(data.splitlines()), "status":"text_only"}
    try:
        source = data.decode("utf-8")
    except UnicodeDecodeError:
        result["status"] = "invalid_encoding"
        return result
    if "\0" in source:
        result["status"] = "invalid_text"
        return result
    if path.endswith(".py"):
        try:
            tree = ast.parse(source, filename=path)
        except (SyntaxError, ValueError):
            result["status"] = "invalid_syntax"
        except RecursionError:
            result["status"] = "analysis_limit"
        else:
            result.update(status="parsed",
                          top_level_functions=sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) for n in tree.body),
                          top_level_classes=sum(isinstance(n,ast.ClassDef) for n in tree.body),
                          top_level_imports=sum(isinstance(n,(ast.Import,ast.ImportFrom)) for n in tree.body))
    return result


def inventory(repo, commit, paths, *, confirmed=False):
    if confirmed is not True:
        raise PermissionError("Explicit inspection confirmation required")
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
        records.append(describe(path, oid, data))
    return {"version":1,"commit":commit,"files":records,"total_bytes":total,
            "parsed":sum(r["status"]=="parsed" for r in records),
            "text_only":sum(r["status"]=="text_only" for r in records),
            "requires_review":sum(r["status"] not in {"parsed","text_only"} for r in records),
            "execution_performed":False,"integration_allowed":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--paths",nargs="+",required=True)
    parser.add_argument("--confirm-inspection",action="store_true")
    args = parser.parse_args()
    try:
        if os.getuid()==0 or not sys.flags.isolated:
            raise PermissionError("Normal-user isolated Python required")
        result = inventory(args.repo,args.commit,args.paths,confirmed=args.confirm_inspection)
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        return 0
    except (ValueError,PermissionError,OSError,subprocess.SubprocessError) as error:
        print(json.dumps({"state":"blocked","error":str(error)[:256],
                          "integration_allowed":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
