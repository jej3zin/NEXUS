"""Create a new local Git workspace from a reviewed, recoverable source draft."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import zlib

from nexus.developer_access import managed_operation
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest, snapshot
from nexus.developer_sandbox import workspace_lock
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.workspace.create"
REVIEW_ACTION = "developer.workspace.review"
MERGE_ACTION = "developer.workspace.merge"
DIVERGENT_ACTION = "developer.workspace.merge_divergent"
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


def build_workspace(work, files, dirs, source_name, receipt_sha, directory_sha, check,
                    *, parent=None, objects=None, review_branch=None, reviewed_head=None,
                    divergent=None):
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
    if divergent is not None and (parent is None or reviewed_head is not None):
        raise ValueError("Invalid divergent merge configuration")
    if reviewed_head is not None and (parent is None or not OID.fullmatch(reviewed_head)):
        raise ValueError("Invalid approved merge head")
    if parent is not None:
        if (not OID.fullmatch(parent) or not review_branch or not NAME.fullmatch(review_branch)
                or review_branch == "main" or not objects):
            raise ValueError("Invalid review parent or branch")
        for relative, value in sorted(objects.items()):
            check()
            _write(work / ".git/objects", relative, value)
        if git("cat-file", "-t", parent).strip() != b"commit":
            raise ValueError("Review parent must be a commit")
        git("update-ref", "refs/heads/main", parent, "0" * 40)
        git("fsck", "--strict", "--no-reflogs", parent)
    if divergent is not None:
        ours, theirs, source_trees = divergent
        if len({parent, ours, theirs}) != 3:
            raise ValueError("Distinct merge parents required")
        for child in (ours, theirs):
            if git("rev-list", "--parents", "-n", "1", child).split() != [child.encode(), parent.encode()]:
                raise ValueError("Merge branches must be direct children of the same base")
        for commit_id, source_files in zip((parent, ours, theirs), source_trees):
            observed = {}
            for row in git("ls-tree", "-r", "-z", commit_id).split(b"\0"):
                if not row:
                    continue
                meta, name = row.split(b"\t", 1)
                mode, kind, blob = meta.decode("ascii").split()
                if mode != "100644" or kind != "blob":
                    raise ValueError("Unsupported parent tree entry")
                observed[name.decode("ascii")] = blob
            if observed != {path: git_blob(value) for path, value in source_files.items()}:
                raise ValueError("Merge parent tree differs from reviewed source")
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
        if mode != "100644" or kind != "blob" or not OID.fullmatch(blob):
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
    if parent is None:
        commit = oid(git("commit-tree", tree, data=message))
        git("update-ref", "refs/heads/main", commit, "0" * 40)
    elif divergent is not None:
        ours, theirs, _ = divergent
        commit = oid(git("commit-tree", tree, "-p", ours, "-p", theirs, data=message))
        if git("rev-list", "--parents", "-n", "1", commit).split() != [commit.encode(), ours.encode(), theirs.encode()]:
            raise ValueError("Merge parent identity mismatch")
        git("update-ref", "refs/heads/main", commit, parent)
        git("fsck", "--strict", "--no-reflogs", commit)
    elif reviewed_head is not None:
        if (git("cat-file", "-t", reviewed_head).strip() != b"commit"
                or git("rev-list", "--parents", "-n", "1", reviewed_head).split()
                   != [reviewed_head.encode(), parent.encode()]
                or oid(git("rev-parse", reviewed_head + "^{tree}")) != tree
                or oid(git("rev-parse", parent + "^{tree}")) == tree):
            raise ValueError("Approved review is not an exact changed child of base")
        git("fsck", "--strict", "--no-reflogs", reviewed_head)
        git("update-ref", "refs/heads/" + review_branch, reviewed_head, "0" * 40)
        git("update-ref", "refs/heads/main", reviewed_head, parent)
        commit = reviewed_head
    else:
        if oid(git("rev-parse", parent + "^{tree}")) == tree:
            raise ValueError("Review must change the source tree")
        commit = oid(git("commit-tree", tree, "-p", parent, data=message))
        git("update-ref", "refs/heads/" + review_branch, commit, "0" * 40)
        git("symbolic-ref", "HEAD", "refs/heads/" + review_branch)
        if (oid(git("rev-parse", commit + "^")) != parent
                or oid(git("rev-parse", "refs/heads/main")) != parent):
            raise ValueError("Review parent identity mismatch")
        git("fsck", "--strict", "--no-reflogs", commit)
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
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(imports):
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


def loose_objects(workspace, expected_head, check, *, review_branch=None, review_head=None):
    """Read bounded loose objects only; never load origin Git configuration."""
    _canonical(workspace, True)
    gitdir = workspace / ".git"
    _canonical(gitdir, True)
    head_ref = "main" if review_branch is None else review_branch
    if review_branch is not None and (not NAME.fullmatch(review_branch)
            or not review_branch.startswith("review-") or not OID.fullmatch(review_head or "")):
        raise ValueError("Invalid reviewed branch identity")
    for relative in ("HEAD", "refs/heads/main", "refs/heads/" + head_ref):
        _canonical(gitdir / relative)
    if (_read(gitdir, "HEAD", 128) != ("ref: refs/heads/" + head_ref + "\n").encode()
            or _read(gitdir, "refs/heads/main", 128) != expected_head.encode() + b"\n"):
        raise PermissionError("Source workspace main identity changed")
    if review_branch is not None and _read(gitdir, "refs/heads/" + head_ref, 128) != review_head.encode() + b"\n":
        raise PermissionError("Reviewed branch identity changed")
    for name in ("commondir", "shallow", "packed-refs", "objects/info/alternates",
                 "objects/info/http-alternates"):
        if os.path.lexists(gitdir / name):
            raise ValueError("Unsupported external or packed Git metadata")
    root = gitdir / "objects"
    _canonical(root, True)
    objects, total, expanded = {}, 0, 0
    for folder in sorted(root.iterdir()):
        check()
        _canonical(folder, True)
        if folder.name in {"info", "pack"}:
            if any(folder.iterdir()):
                raise ValueError("Only standalone loose Git objects supported")
            continue
        if not re.fullmatch(r"[0-9a-f]{2}", folder.name):
            raise ValueError("Unexpected Git object directory")
        for path in sorted(folder.iterdir()):
            check()
            _canonical(path)
            if not re.fullmatch(r"[0-9a-f]{38}", path.name) or len(objects) >= 256:
                raise ValueError("Invalid or excessive Git objects")
            relative = folder.name + "/" + path.name
            data = _read(root, relative, 2 * 1024**2)
            total += len(data)
            if total > 16 * 1024**2:
                raise ValueError("Git object budget exceeded")
            try:
                decoder = zlib.decompressobj()
                raw = decoder.decompress(data, 2 * 1024**2 + 1)
            except zlib.error as exc:
                raise ValueError("Corrupt Git object") from exc
            if (len(raw) > 2 * 1024**2 or not decoder.eof
                    or decoder.unconsumed_tail or decoder.unused_data):
                raise ValueError("Invalid or oversized expanded Git object")
            expanded += len(raw)
            header, sep, body = raw.partition(b"\0")
            if (expanded > 16 * 1024**2 or not sep
                    or not re.fullmatch(rb"(blob|tree|commit) (0|[1-9][0-9]{0,7})", header)
                    or int(header.split(b" ")[1]) != len(body)
                    or hashlib.sha1(raw, usedforsecurity=False).hexdigest() != folder.name + path.name):
                raise ValueError("Invalid Git object identity or expanded budget")
            objects[relative] = data
    if expected_head[:2] + "/" + expected_head[2:] not in objects:
        raise ValueError("Missing reviewed parent object")
    return objects


def prepare_review(root, guardian, origin_name, source_name, target_name, review_branch,
                   expected_head, expected_receipt, *, confirm):
    """Create independent review workspace, with main at base and review at child."""
    if (not all(isinstance(n, str) and NAME.fullmatch(n)
                for n in (origin_name, source_name, target_name, review_branch))
            or origin_name == target_name or not review_branch.startswith("review-")
            or not isinstance(expected_head, str) or not OID.fullmatch(expected_head)
            or not isinstance(expected_receipt, str) or not SHA.fullmatch(expected_receipt)):
        raise ValueError("Invalid review identity")
    root = Path(root)
    imports = root / "source-imports"
    workspaces = root / "workspaces"
    original = imports / source_name
    origin = workspaces / origin_name
    target = workspaces / target_name
    with managed_operation(root, guardian, approval_action=REVIEW_ACTION) as check, workspace_lock(imports), workspace_lock(workspaces):
        if os.path.lexists(target):
            raise FileExistsError("Developer review workspace already exists")
        files, dirs = snapshot(original, expected_receipt, check)
        objects = loose_objects(origin, expected_head, check)
        directory_sha = digest(json.dumps(dirs, separators=(",", ":")).encode())
        scope = (f"workspace-review:{origin_name}:{target_name}:{review_branch}:{expected_head}:"
                 f"{source_name}:{expected_receipt}:{directory_sha}")
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit review confirmation required")
        check()
        token = guardian.approve(REVIEW_ACTION, scope)
        guardian.require(REVIEW_ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        manager, state = root.parents[3], root.parents[1]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-review-", dir=manager) as temp:
            stage = Path(temp) / "workspace"
            stage.mkdir(mode=0o700)
            evidence = build_workspace(stage, files, dirs, source_name, expected_receipt,
                                       directory_sha, check, parent=expected_head,
                                       objects=objects, review_branch=review_branch)
            if (snapshot(original, expected_receipt, check) != (files, dirs)
                    or loose_objects(origin, expected_head, check) != objects):
                raise PermissionError("Review inputs changed during preparation")
            inventory(state, prepared=(stage, target.relative_to(state).as_posix()))
            with guardian.authorized_publication(epoch, ("developer.execute",)):
                check()
                if os.path.lexists(target):
                    raise FileExistsError("Developer review workspace already exists")
                os.rename(stage, target)
                _sync_directory(workspaces)
            check()
            return {**evidence, "workspace": target_name, "branch": review_branch,
                    "base_sha": expected_head, "source_receipt_sha256": expected_receipt}


def merge_review(root, guardian, review_name, source_name, target_name, review_branch,
                 expected_base, expected_head, expected_receipt, *, confirm):
    """Publish a separate fast-forward result; never mutate origin or review.

    The fresh confirmation is mandatory even if an old record says approved.
    Both refs in the new workspace point to the exact reviewed commit.
    """
    if (not all(isinstance(n, str) and NAME.fullmatch(n)
                for n in (review_name, source_name, target_name, review_branch))
            or review_name == target_name or not review_branch.startswith("review-")
            or not all(isinstance(v, str) and OID.fullmatch(v) for v in (expected_base, expected_head))
            or expected_base == expected_head
            or not isinstance(expected_receipt, str) or not SHA.fullmatch(expected_receipt)):
        raise ValueError("Invalid merge identity")
    root = Path(root)
    imports = root / "source-imports"
    workspaces = root / "workspaces"
    draft, review, target = imports / source_name, workspaces / review_name, workspaces / target_name
    with managed_operation(root, guardian, approval_action=MERGE_ACTION) as check, workspace_lock(imports), workspace_lock(workspaces):
        if os.path.lexists(target):
            raise FileExistsError("Merge destination already exists")
        files, dirs = snapshot(draft, expected_receipt, check)
        objects = loose_objects(review, expected_base, check,
                                review_branch=review_branch, review_head=expected_head)
        directory_sha = digest(json.dumps(dirs, separators=(",", ":")).encode())
        scope = (f"workspace-merge:{review_name}:{target_name}:{review_branch}:"
                 f"{expected_base}:{expected_head}:{source_name}:{expected_receipt}:{directory_sha}")
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit merge confirmation required")
        check()
        token = guardian.approve(MERGE_ACTION, scope)
        guardian.require(MERGE_ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        manager, state = root.parents[3], root.parents[1]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-merge-", dir=manager) as temp:
            stage = Path(temp) / "workspace"
            stage.mkdir(mode=0o700)
            evidence = build_workspace(stage, files, dirs, source_name, expected_receipt,
                                       directory_sha, check, parent=expected_base, objects=objects,
                                       review_branch=review_branch, reviewed_head=expected_head)
            if (snapshot(draft, expected_receipt, check) != (files, dirs)
                    or loose_objects(review, expected_base, check, review_branch=review_branch,
                                     review_head=expected_head) != objects):
                raise PermissionError("Merge inputs changed during preparation")
            # The receipt is historical evidence, never a reusable grant.
            receipt = {"version": 1, "kind": "fast-forward", "workspace": target_name,
                       "review_workspace": review_name, "review_branch": review_branch,
                       "base_sha": expected_base, "head_sha": expected_head,
                       "tree_sha": evidence["tree_sha"], "source_receipt_sha256": expected_receipt,
                       "directory_sha256": directory_sha}
            _write(stage / ".git", "nexus-merge.json",
                   (json.dumps(receipt, sort_keys=True) + "\n").encode())
            inventory(state, prepared=(stage, target.relative_to(state).as_posix()))
            with guardian.authorized_publication(epoch, ("developer.execute",)):
                check()
                if os.path.lexists(target):
                    raise FileExistsError("Merge destination already exists")
                os.rename(stage, target)
                _sync_directory(workspaces)
            check()
            return {**evidence, **receipt, "branch": "main"}


def resolved_inputs(imports, names, receipts, resolved, resolved_sha, check):
    from nexus.developer_conflicts import read_inputs, reconcile, describe, canonical_digest, text_value
    inputs = read_inputs(imports, names, receipts, check)
    files, dirs = snapshot(resolved, resolved_sha, check)
    raw = _read(resolved, "receipt.json", 1024**2)
    if digest(raw) != resolved_sha:
        raise PermissionError("Resolution receipt changed")
    doc = json.loads(raw)
    result, expected_dirs, conflicts = reconcile(inputs, check)
    preview = describe(names, receipts, inputs, conflicts)
    choices = json.loads(_read(resolved, "resolution.json", 8 * 1024**2))
    if (doc.get("kind") != "three-way-source" or doc.get("parents") != list(names)
            or doc.get("parent_receipts") != list(receipts)
            or doc.get("preview_sha256") != preview["identity"]
            or not isinstance(choices, dict)
            or set(choices) != {item["path"] for item in conflicts}
            or doc.get("resolution_sha256") != canonical_digest(choices)):
        raise PermissionError("Resolution evidence does not match reviewed inputs")
    for path, value in choices.items():
        check()
        if value is not None:
            if not isinstance(value, str):
                raise ValueError("Invalid resolution text")
            data = value.encode("utf-8")
            text_value(data)
            result[path] = data
    if files != result or dirs != expected_dirs:
        raise PermissionError("Resolved tree differs from recorded choices")
    return inputs, files, dirs


def merge_divergent(root, guardian, review_names, review_branches, base, heads,
                    source_names, source_receipts, resolved_name, resolved_sha,
                    target_name, *, confirm):
    """Create a separate two-parent merge from two direct siblings and a verified resolution."""
    groups = (review_names, review_branches, heads)
    if (not all(isinstance(g, (tuple, list)) and len(g) == 2 for g in groups)
            or not all(isinstance(n, str) and NAME.fullmatch(n)
                       for n in (*review_names, *review_branches, resolved_name, target_name))
            or len(set((*review_names, target_name))) != 3
            or not all(b.startswith("review-") for b in review_branches)
            or not all(isinstance(s, str) and OID.fullmatch(s) for s in (base, *heads))
            or len(set((base, *heads))) != 3
            or not isinstance(resolved_sha, str) or not SHA.fullmatch(resolved_sha)
            or not isinstance(source_names, (tuple, list)) or len(source_names) != 3
            or not isinstance(source_receipts, (tuple, list)) or len(source_receipts) != 3
            or resolved_name in source_names):
        raise ValueError("Invalid divergent merge identity")
    review_names, review_branches, heads = map(tuple, groups)
    source_names, source_receipts = tuple(source_names), tuple(source_receipts)
    root = Path(root)
    imports, workspaces = root / "source-imports", root / "workspaces"
    resolved, target = imports / resolved_name, workspaces / target_name
    with managed_operation(root, guardian, approval_action=DIVERGENT_ACTION) as check, workspace_lock(imports), workspace_lock(workspaces):
        if os.path.lexists(target):
            raise FileExistsError("Merge destination already exists")
        inputs, files, dirs = resolved_inputs(imports, source_names, source_receipts,
                                              resolved, resolved_sha, check)
        def load_objects():
            return tuple(loose_objects(workspaces / name, base, check,
                         review_branch=branch, review_head=child)
                         for name, branch, child in zip(review_names, review_branches, heads))
        copies = load_objects()
        objects = dict(copies[0])
        for name, value in copies[1].items():
            if name in objects and objects[name] != value:
                raise ValueError("Inconsistent shared Git object")
            objects[name] = value
        if len(objects) > 256 or sum(map(len, objects.values())) > 16 * 1024**2:
            raise ValueError("Combined Git object budget exceeded")
        directory_sha = digest(json.dumps(dirs, separators=(",", ":")).encode())
        evidence_identity = {"reviews": review_names, "branches": review_branches, "base": base,
                             "heads": heads, "sources": source_names, "receipts": source_receipts,
                             "resolved": resolved_name, "resolved_sha256": resolved_sha,
                             "target": target_name, "directory_sha256": directory_sha}
        identity_sha = digest(json.dumps(
            evidence_identity, sort_keys=True, separators=(",", ":")).encode())
        scope = (f"workspace-merge-divergent:{target_name}:{base}:{heads[0]}:{heads[1]}:"
                 f"{resolved_sha}:{identity_sha}")
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit divergent merge confirmation required")
        check()
        token = guardian.approve(DIVERGENT_ACTION, scope)
        guardian.require(DIVERGENT_ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        manager, state = root.parents[3], root.parents[1]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-divergent-", dir=manager) as temp:
            stage = Path(temp) / "workspace"
            stage.mkdir(mode=0o700)
            evidence = build_workspace(stage, files, dirs, resolved_name, resolved_sha,
                                       directory_sha, check, parent=base, objects=objects,
                                       review_branch="review-merge",
                                       divergent=(*heads, tuple(item[0] for item in inputs)))
            if (resolved_inputs(imports, source_names, source_receipts, resolved, resolved_sha, check)
                    != (inputs, files, dirs) or load_objects() != copies):
                raise PermissionError("Divergent merge inputs changed")
            receipt = {**evidence_identity, **evidence, "version": 1, "kind": "two-parent",
                       "branch": "main", "approval_scope": scope}
            _write(stage / ".git", "nexus-merge.json",
                   (json.dumps(receipt, sort_keys=True) + "\n").encode())
            inventory(state, prepared=(stage, target.relative_to(state).as_posix()))
            with guardian.authorized_publication(epoch, ("developer.execute",)):
                check()
                if os.path.lexists(target):
                    raise FileExistsError("Merge destination already exists")
                os.rename(stage, target)
                _sync_directory(workspaces)
            check()
            return {**receipt, "workspace": target_name}
