"""Three-way source draft reconciliation without modifying any input.

This does not perform a Git merge or infer common ancestry. The operator
explicitly selects a reviewed base and two reviewed versions.
"""
import json
import os
from pathlib import Path
import tempfile

from nexus.developer_access import managed_operation
from nexus.developer_import import MAX_FILE, MAX_TOTAL, _sync_directory
from nexus.developer_patch import NAME, SHA, digest, snapshot, text_lines
from nexus.developer_sandbox import workspace_lock
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _write
from nexus.local_update_state import inventory

ACTION = "developer.source.resolve"
MAX_CONFLICTS = 64
MAX_TEXT = 16 * 1024


def canonical_digest(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def text_value(raw):
    if raw is None:
        return None
    if len(raw) > MAX_TEXT:
        raise ValueError("Conflict text exceeds capacity")
    text_lines(raw)
    return raw.decode("utf-8")


def read_inputs(imports, names, receipts, check):
    if (not isinstance(names, (tuple, list)) or len(names) != 3
            or not all(isinstance(n, str) and NAME.fullmatch(n) for n in names)
            or len(set(names)) != 3
            or not isinstance(receipts, (tuple, list)) or len(receipts) != 3
            or not all(isinstance(s, str) and SHA.fullmatch(s) for s in receipts)):
        raise ValueError("Expected three distinct reviewed drafts")
    return tuple(snapshot(imports / n, s, check) for n, s in zip(names, receipts))


def reconcile(inputs, check):
    base, ours, theirs = (item[0] for item in inputs)
    # Conservatively retain all directories; structural collisions are
    # rejected, not resolved by silently deleting files or directories.
    dirs = tuple(sorted(set().union(*(item[1] for item in inputs))))
    result, conflicts = {}, []
    for path in sorted(set(base) | set(ours) | set(theirs)):
        check()
        b, o, t = base.get(path), ours.get(path), theirs.get(path)
        if o == t:
            value = o
        elif o == b:
            value = t
        elif t == b:
            value = o
        else:
            if len(conflicts) >= MAX_CONFLICTS:
                raise ValueError("Too many conflicts")
            conflicts.append({"path": path, "base": text_value(b),
                              "ours": text_value(o), "theirs": text_value(t)})
            continue
        if value is not None:
            result[path] = value
    return result, dirs, conflicts


def describe(names, receipts, inputs, conflicts):
    identity = {"version": 1, "drafts": list(names), "receipts": list(receipts),
                "directories": [list(item[1]) for item in inputs],
                "conflicts": conflicts}
    return {**identity, "identity": canonical_digest(identity)}


def preview_conflicts(root, guardian, names, receipts):
    """Trusted controller preview only; no publication or approval."""
    imports = Path(root) / "source-imports"
    with managed_operation(root, guardian) as check, workspace_lock(imports):
        inputs = read_inputs(imports, names, receipts, check)
        _, _, conflicts = reconcile(inputs, check)
        check()
        return describe(names, receipts, inputs, conflicts)


def resolve_conflicts(root, guardian, names, receipts, target_name,
                      expected_identity, resolutions, *, confirm):
    """Publish a new non-executable draft, with explicit choices for all conflicts.

    resolutions maps each conflicting path to a UTF-8 string or None (delete).
    The exact preview identity and resolution digest bind fresh confirmation.
    """
    if (not isinstance(target_name, str) or not NAME.fullmatch(target_name)
            or not isinstance(expected_identity, str) or not SHA.fullmatch(expected_identity)
            or not isinstance(resolutions, dict) or len(resolutions) > MAX_CONFLICTS):
        raise ValueError("Invalid resolution identity")
    # Copy caller-owned choices; no mutable state crosses confirmation.
    choices = dict(resolutions)
    root = Path(root)
    imports = root / "source-imports"
    target = imports / target_name
    if not isinstance(names, (tuple, list)) or not isinstance(receipts, (tuple, list)):
        raise ValueError("Expected three distinct reviewed drafts")
    names, receipts = tuple(names), tuple(receipts)
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(imports):
        inputs = read_inputs(imports, names, receipts, check)
        if target_name in names or os.path.lexists(target):
            raise FileExistsError("Resolution destination already exists")
        result, dirs, conflicts = reconcile(inputs, check)
        preview = describe(names, receipts, inputs, conflicts)
        if preview["identity"] != expected_identity:
            raise PermissionError("Conflict preview changed")
        if set(choices) != {item["path"] for item in conflicts}:
            raise ValueError("Resolve every conflict exactly once")
        for path, value in sorted(choices.items()):
            check()
            if value is not None:
                if not isinstance(value, str):
                    raise ValueError("Resolution must be text or null")
                raw = value.encode("utf-8")
                text_value(raw)
                result[path] = raw
        for path in result:
            parts = Path(path).parts
            if path in dirs or any("/".join(parts[:i]) in result
                                   for i in range(1, len(parts))):
                raise ValueError("Resolution file/directory collision")
        total = sum(map(len, result.values()))
        if (not result or len(result) + len(dirs) > 256 or total > MAX_TOTAL
                or any(len(v) > MAX_FILE for v in result.values())):
            raise ValueError("Resolved source exceeds capacity or is empty")
        resolution_sha = canonical_digest(choices)
        scope = f"source-resolve:{target_name}:{expected_identity}:{resolution_sha}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit resolution confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        manager, state = root.parents[3], root.parents[1]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-resolve-", dir=manager) as temp:
            wrapper = Path(temp) / "draft"
            wrapper.mkdir(mode=0o700)
            source = wrapper / "source"
            source.mkdir(mode=0o700)
            for relative in dirs:
                check()
                (source / relative).mkdir(mode=0o700, parents=True, exist_ok=True)
            for relative, value in sorted(result.items()):
                check()
                _write(source, relative, value)
            receipt = {"version": 1, "name": target_name, "state": "prepared",
                       "executable": False, "kind": "three-way-source",
                       "parents": list(names), "parent_receipts": list(receipts),
                       "preview_sha256": expected_identity, "resolution_sha256": resolution_sha,
                       "resolved": sorted(choices), "files": len(result), "bytes": total,
                       "manifest": [{"path": path, "bytes": len(value), "sha256": digest(value)}
                                    for path, value in sorted(result.items())]}
            _write(wrapper, "receipt.json", (json.dumps(receipt, sort_keys=True) + "\n").encode())
            _write(wrapper, "resolution.json", (json.dumps(choices, sort_keys=True) + "\n").encode())
            for directory, _, _ in os.walk(wrapper, topdown=False):
                check()
                _sync_directory(Path(directory))
            if read_inputs(imports, names, receipts, check) != inputs:
                raise PermissionError("Resolution inputs changed")
            inventory(state, prepared=(wrapper, target.relative_to(state).as_posix()))
            with guardian.authorized_publication(epoch, ("developer.execute",)):
                check()
                if os.path.lexists(target):
                    raise FileExistsError("Resolution destination already exists")
                os.rename(wrapper, target)
                _sync_directory(imports)
            check()
            return receipt
