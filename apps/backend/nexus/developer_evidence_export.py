"""Export exact diagnostic JSON, independently approved, never overwrite."""
import json
import os
from pathlib import Path
import tempfile

from nexus.developer_access import managed_operation
from nexus.developer_app_recovery import encoded
from nexus.developer_patch import NAME, digest
from nexus.developer_sandbox import workspace_lock
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write, _sync_dir

ACTION = "developer.apps.evidence.export"
MAX_EXPORT = 1024**2
MAX_EXPORTS = 64


def export_target(root, name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("Invalid evidence export name")
    manager = Path(root).parents[3]
    _canonical(manager, True)
    directory = manager / "developer-app-exports"
    if os.path.lexists(directory):
        _canonical(directory, True)
    target = directory / (name + ".json")
    if os.path.lexists(target):
        raise FileExistsError("Evidence export already exists")
    return target


def export_evidence(root, guardian, name, result, *, confirm):
    """Persist an exact result, not a new grant or attestation of its origin."""
    if not isinstance(result, dict) or result.get("authorization_to_execute", False) is not False:
        raise PermissionError("Cannot export transaction authority")
    raw = encoded(result)
    if not 0 < len(raw) <= MAX_EXPORT:
        raise ValueError("Evidence export exceeds capacity")
    sha = digest(raw)
    root = Path(root)
    with managed_operation(root, guardian, approval_action=ACTION) as check:
        target = export_target(root, name)
        scope = f"apps-evidence-export:{name}:{sha}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit evidence export confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        directory = target.parent
        directory.mkdir(mode=0o700, exist_ok=True)
        _canonical(directory, True)
        _sync_dir(directory.parent)
        with workspace_lock(directory):
            if os.path.lexists(target):
                raise FileExistsError("Evidence export already exists")
            if len(list(directory.iterdir())) >= MAX_EXPORTS + 1:
                raise ValueError("Evidence export capacity exceeded")
            with tempfile.TemporaryDirectory(prefix=".developer-export-", dir=directory.parent) as temp:
                stage = Path(temp)
                _write(stage, "evidence.json", raw)
                if _read(stage, "evidence.json", MAX_EXPORT) != raw:
                    raise PermissionError("Evidence export staging mismatch")
                check()
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    # Atomic no-replace publication even if a non-cooperating
                    # process creates the destination after the preflight.
                    os.link(stage / "evidence.json", target, follow_symlinks=False)
                    (stage / "evidence.json").unlink()
                    _sync_dir(stage)
                    _sync_dir(directory)
                _canonical(target)
                if _read(directory, target.name, MAX_EXPORT) != raw:
                    raise PermissionError("Published evidence changed")
                check()
    return {"path": str(target), "sha256": sha, "bytes": len(raw),
            "authorization_to_execute": False}
