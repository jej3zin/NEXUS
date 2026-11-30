"""Bounded three-way conflict editor for regular text files in an existing merge."""
import hashlib
import json
import re
from nexus.developer_patch import safe_path
from nexus.developer_native_review import native_confirm
from nexus.developer_sandbox import GIT_PREFIX, operation_scope, require_ticket, run_isolated, workspace_lock

SHA = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
MAX_TEXT = 16 * 1024


def text_bytes(value):
    if not isinstance(value, str) or "\ufffd" in value or "\0" in value:
        raise ValueError("Only decodable text is supported")
    raw = value.encode("utf-8")
    if len(raw) > MAX_TEXT:
        raise ValueError("Conflict text too large")
    return raw


def parse_stages(output, path):
    safe_path(path)
    if not output.endswith("\0"):
        raise ValueError("No supported conflict")
    stages = {}
    for entry in output[:-1].split("\0"):
        meta, sep, name = entry.partition("\t")
        fields = meta.split()
        if (not sep or name != path or len(fields) != 3 or fields[0] != "100644"
                or not SHA.fullmatch(fields[1]) or fields[2] not in {"1", "2", "3"}
                or fields[2] in stages):
            raise ValueError("Only three-way regular text conflicts are supported")
        stages[fields[2]] = fields[1]
    if set(stages) != {"1", "2", "3"}:
        raise ValueError("All three conflict stages are required")
    return stages


def identity(workspace, path, head, other, stages):
    return hashlib.sha256(json.dumps([workspace, path, head, other, stages],
                                    sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def preview_text(snapshot, resolution):
    raw = text_bytes(resolution)
    def escape(value):
        return "\n".join(ascii(line)[1:-1] for line in value.split("\n"))
    digest = hashlib.sha256(raw).hexdigest()
    text = ("NEXUS — resolução de conflito\n"
            "Aprovar substitui apenas as entradas em conflito no índice Git. "
            "Não altera o arquivo de trabalho nem cria commit.\n\n"
            f"Workspace: {snapshot['workspace']}\nArquivo: {snapshot['path']}\n"
            f"HEAD: {snapshot['head']}\nMERGE_HEAD: {snapshot['other']}\n"
            f"Identidade: {snapshot['identity']}\nSHA-256: {digest}\n\n")
    for label, key in (("BASE", "base"), ("NOSSA VERSÃO", "ours"), ("OUTRA VERSÃO", "theirs")):
        text += label + "\n" + escape(snapshot[key]) + "\n\n"
    text += "RESOLUÇÃO PROPOSTA\n" + escape(resolution)
    return text, digest, raw


def conflict_edit(root, workspace_name, path, guardian, *, expected=None, resolution=None):
    if not NAME.fullmatch(workspace_name):
        raise ValueError("Invalid workspace")
    safe_path(path)
    workspace = root / workspace_name
    if workspace.is_symlink() or not workspace.is_dir() or (workspace / ".git").is_symlink() or not (workspace / ".git").is_dir():
        raise ValueError("Managed Git workspace required")
    with workspace_lock(root), operation_scope(guardian) as ticket:
        def check():
            require_ticket(guardian, ticket)
        def git(*args, write=False, input_bytes=None):
            check()
            result = run_isolated(workspace, root, [*GIT_PREFIX, "--literal-pathspecs", *args],
                                  guardian, True, write=write, input_bytes=input_bytes, operation_ticket=ticket)
            check()
            if result["exit_code"]:
                raise ValueError("Git conflict operation failed")
            return result["log"]
        def current():
            heads = git("rev-parse", "--verify", "HEAD^{commit}").strip(), git("rev-parse", "--verify", "MERGE_HEAD^{commit}").strip()
            if not all(SHA.fullmatch(v) for v in heads):
                raise ValueError("Existing merge required")
            stages = parse_stages(git("ls-files", "--unmerged", "-z", "--", path), path)
            return heads, stages, identity(workspace_name, path, *heads, stages)
        heads, stages, token = current()
        if expected is not None and token != expected:
            raise ValueError("Conflict changed; reload the editor")
        versions = {}
        for label, stage in (("base", "1"), ("ours", "2"), ("theirs", "3")):
            sha = stages[stage]
            size = git("cat-file", "-s", sha).strip()
            if not size.isdecimal() or int(size) > MAX_TEXT:
                raise ValueError("Conflict blob too large")
            value = git("cat-file", "blob", sha)
            if len(text_bytes(value)) != int(size):
                raise ValueError("Conflict blob is not lossless text")
            versions[label] = value
        snapshot = {"workspace": workspace_name, "path": path, "head": heads[0],
                    "other": heads[1], "identity": token, **versions}
        if expected is None:
            return snapshot
        text, digest, raw = preview_text(snapshot, resolution)
        native_confirm(root.parent, text, check)
        check()
        if current() != (heads, stages, token):
            raise ValueError("Conflict changed after confirmation")
        scope = f"conflict:{workspace_name}:{token}:{digest}"
        approval = guardian.approve("developer.conflict.stage", scope)
        guardian.require("developer.conflict.stage", scope=scope, approval=approval)
        check()
        blob = git("hash-object", "-w", "--stdin", write=True, input_bytes=raw).strip()
        if not SHA.fullmatch(blob):
            raise ValueError("Invalid resolution blob")
        if current() != (heads, stages, token):
            raise ValueError("Conflict changed before staging")
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", write=True)
        check()
        return {"state": "index-resolved", "path": path, "identity": token,
                "resolution_sha256": digest, "blob_sha": blob}
