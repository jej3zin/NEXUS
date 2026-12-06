"""Create a new local Git workspace from a reviewed, recoverable source draft."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest, snapshot
from nexus.developer_sandbox import workspace_lock
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _write
from nexus.local_update_state import inventory

ACTION = "developer.workspace.create"
OID = re.compile(r"[0-9a-f]{40}")
GIT = ("/usr/bin/git", "--no-pager", "--no-replace-objects",
       "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
       "-c", "protocol.allow=never", "-c", "core.autocrlf=false",
       "-c", "core.attributesFile=/dev/null", "-c", "core.excludesFile=/dev/null",
       "-c", "commit.gpgsign=false", "-c", "gc.auto=0",
       "-c", "maintenance.auto=false")


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data,
                        usedforsecurity=False).hexdigest()


def build_workspace(work, files, dirs, source_name, receipt_sha, directory_sha, check):
    """Only called on a newly created private staging directory, never an existing repository."""
    _canonical(work, True)
    if any(work.iterdir()) or not files:
        raise ValueError("Empty staging directory and nonempty source required")
    # Repository control files are not interpreted or promoted by this path.
    if any(part.casefold() in {".gitattributes", ".gitmodules"}
           for path in (*files, *dirs) for part in path.split("/")):
        raise ValueError("Repository attributes and submodules require separate review")
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent",
           "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "",
           "GIT_TERMINAL_PROMPT": "0", "GIT_LITERAL_PATHSPECS": "1",
           "GIT_AUTHOR_NAME": "NEXUS Developer", "GIT_AUTHOR_EMAIL": "developer@localhost",
           "GIT_COMMITTER_NAME": "NEXUS Developer", "GIT_COMMITTER_EMAIL": "developer@localhost"}
    deadline = time.monotonic() + 60

    def git(*args, data=b""):
        check()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Workspace preparation deadline exceeded")
        result = subprocess.run([*GIT, "-C", str(work), *args], input=data,
                                capture_output=True, check=True, env=env,
                                timeout=min(5, remaining), umask=0o077)
        check()
        if len(result.stdout) > 1024**2:
            raise ValueError("Unexpected Git output size")
        return result.stdout

    def oid(raw):
        value = raw.decode("ascii").strip()
        if not OID.fullmatch(value):
            raise ValueError("Invalid Git object identity")
        return value

    git("init", "--quiet", "--template=", "--object-format=sha1", "--initial-branch=main")
    for relative in dirs:
        check()
        (work / relative).mkdir(mode=0o700, parents=True, exist_ok=True)
    expected = {}
    entries = []
    for relative, raw in sorted(files.items()):
        check()
        _write(work, relative, raw)
        blob = oid(git("hash-object", "-w", "--stdin", data=raw))
        if blob != git_blob(raw):
            raise ValueError("Git blob differs from reviewed bytes")
        expected[relative] = blob
        entries.append(f"100644 {blob}\t{relative}".encode("ascii") + b"\0")
    git("update-index", "--add", "-z", "--index-info", data=b"".join(entries))
    tree = oid(git("write-tree"))
    observed = {}
    for row in git("ls-tree", "-r", "-z", tree).split(b"\0"):
        if not row:
            continue
        meta, path = row.split(b"\t", 1)
        mode, kind, blob = meta.decode("ascii").split()
        if mode != "100644" or kind != "blob" or not OID.fullmatch(blob.decode() if isinstance(blob, bytes) else blob):
            raise ValueError("Unexpected Git tree entry")
        name = path.decode("ascii")
        if name in observed:
            raise ValueError("Duplicate Git tree entry")
        observed[name] = blob
    if observed != expected:
        raise ValueError("Git tree differs from reviewed source")
    message = (f"NEXUS reviewed source: {source_name}\n\n"
               f"Draft receipt SHA256: {receipt_sha}\n"
               f"Directory SHA256: {directory_sha}\n").encode("ascii")
    commit = oid(git("commit-tree", tree, data=message))
    git("update-ref", "refs/heads/main", commit, "0" * 40)
    if (oid(git("rev-parse", "--verify", "HEAD^{commit}")) != commit
            or oid(git("rev-parse", "--verify", "HEAD^{tree}")) != tree
            or git("status", "--porcelain", "--untracked-files=all", "--ignored=matching").strip()):
        raise ValueError("Workspace final Git identity mismatch")
    for directory, children, names in os.walk(work, topdown=False, followlinks=False):
        check()
        parent = Path(directory)
        for name in names:
            path = parent / name
            _canonical(path)
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        _sync_directory(parent)
    return {"commit_sha": commit, "tree_sha": tree}


def promote_draft(root, guardian, source_name, workspace_name, expected_receipt, *, confirm):
    """Trusted operator prepares a new branch/workspace, not an update to NEXUS."""
    if (not all(isinstance(n, str) and NAME.fullmatch(n) for n in (source_name, workspace_name))
            or not isinstance(expected_receipt, str) or not SHA.fullmatch(expected_receipt)):
        raise ValueError("Invalid workspace identity")
    root = Path(root)
    imports = root / "source-imports"
    original = imports / source_name
    workspaces = root / "workspaces"
    target = workspaces / workspace_name
    with managed_operation(root, guardian) as check, workspace_lock(imports):
        files, dirs = snapshot(original, expected_receipt, check)
        directory_sha = digest(json.dumps(dirs, separators=(",", ":")).encode())
        scope = f"workspace-create:{source_name}:{workspace_name}:{expected_receipt}:{directory_sha}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit workspace confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        workspaces.mkdir(mode=0o700, exist_ok=True)
        _canonical(workspaces, True)
        _sync_directory(root)
        with workspace_lock(workspaces):
            if os.path.lexists(target):
                raise FileExistsError("Developer workspace already exists")
            state = root.parents[1]
            manager = root.parents[3]
            _canonical(manager, True)
            with tempfile.TemporaryDirectory(prefix=".developer-workspace-", dir=manager) as temp:
                stage = Path(temp) / "workspace"
                stage.mkdir(mode=0o700)
                evidence = build_workspace(stage, files, dirs, source_name, expected_receipt, directory_sha, check)
                if snapshot(original, expected_receipt, check) != (files, dirs):
                    raise PermissionError("Source changed during workspace preparation")
                inventory(state, prepared=(stage, target.relative_to(state).as_posix()))
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Developer workspace already exists")
                    os.rename(stage, target)
                    _sync_directory(workspaces)
                check()
                return {**evidence, "workspace": workspace_name, "source": source_name,
                        "source_receipt_sha256": expected_receipt, "branch": "main"}
