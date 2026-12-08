"""Data-only recovery rehearsal on disposable, private filesystem trees.

Uses the actual managed backup primitives. Never copies or restores /,
system binaries, the live Pacman database, or user configuration.
"""
import os
from pathlib import Path
import tempfile

from nexus.developer_access import managed_operation
from nexus.developer_app_recovery import encoded
from nexus.developer_patch import digest
from nexus.developer_storage import mountinfo, parse_mountinfo, path_storage
from nexus.guardian_storage import _canonical
from nexus.local_update_config import snapshot_config, recover_config, _read, _write

ACTION = "developer.apps.restore.drill"
FIXTURE = {
    "etc/fixture.conf": b"setting=original\n",
    "usr/share/fixture/data": b"original package data\n",
    "var/lib/pacman/local/fixture-1-1/desc": b"%NAME%\nfixture\n\n%VERSION%\n1-1\n\n",
}
ADDED = "usr/share/fixture/new-data"
LIMIT = 1024 * 1024


def tree_manifest(root):
    """Exact private regular-file tree; reject links and unexpected modes."""
    _canonical(root, True)
    files, directories = {}, []
    count = 0
    total = 0

    def fail(error):
        raise error

    for directory, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        for name in sorted(dirs + names):
            path = Path(directory) / name
            relative = path.relative_to(root).as_posix()
            count += 1
            if count > 64:
                raise ValueError("Recovery drill tree exceeds entry limit")
            if name in dirs:
                info = _canonical(path, True)
                if info.st_mode & 0o7777 != 0o700:
                    raise ValueError("Unexpected recovery directory mode")
                directories.append(relative)
            else:
                info = _canonical(path)
                if info.st_mode & 0o7777 != 0o600:
                    raise ValueError("Unexpected recovery file mode")
                data = _read(root, relative, LIMIT - total)
                total += len(data)
                files[relative] = {"bytes": len(data), "sha256": digest(data)}
    return {"files": files, "directories": sorted(directories)}


def simulate_failure(tree):
    # Only called on our newly generated private fixture.
    (tree / "etc/fixture.conf").write_bytes(b"setting=changed\n")
    (tree / "usr/share/fixture/data").unlink()
    _write(tree, ADDED, b"unexpected new file\n")


def restore_drill(root, guardian, *, confirm):
    """Demonstrate exact recovery of a small data-only fixture, never host rollback."""
    root = Path(root)
    with managed_operation(root, guardian, approval_action=ACTION) as check:
        scope = "apps-restore-drill:private-data-fixture:backup-and-recover"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit restore drill confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        manager = root.parents[3]
        _canonical(manager, True)
        table = mountinfo()
        location = path_storage(parse_mountinfo(table), manager)
        if location.get("status") != "observed" or location.get("read_only"):
            raise PermissionError("Writable drill filesystem not observed")
        with tempfile.TemporaryDirectory(prefix=".developer-restore-drill-", dir=manager) as temp:
            directory = Path(temp)
            source, backup, restored = (directory / name for name in ("source", "backup", "restored"))
            source.mkdir(mode=0o700)
            for name, content in sorted(FIXTURE.items()):
                check()
                _write(source, name, content)
            baseline = tree_manifest(source)
            manifest_sha = snapshot_config(source, backup, tuple(sorted(FIXTURE)))
            check()
            if tree_manifest(source) != baseline:
                raise PermissionError("Recovery drill baseline changed")
            simulate_failure(source)
            damaged = tree_manifest(source)
            if (damaged == baseline or damaged["files"].get("etc/fixture.conf") == baseline["files"]["etc/fixture.conf"]
                    or "usr/share/fixture/data" in damaged["files"]
                    or ADDED not in damaged["files"]):
                raise ValueError("Recovery drill failure simulation incomplete")
            check()
            recover_config(backup, restored, manifest_sha)
            check()
            recovered = tree_manifest(restored)
            if recovered != baseline:
                raise ValueError("Restored fixture differs from baseline")
            if tree_manifest(source) != damaged:
                raise PermissionError("Recovery modified the damaged source")
            if mountinfo() != table:
                raise PermissionError("Mount table changed during restore drill")
            check()
            result = {"version": 1, "kind": "private-data-restore-drill",
                      "filesystem": location["filesystem"], "device": location["device"],
                      "backup_manifest_sha256": manifest_sha,
                      "baseline_sha256": digest(encoded(baseline)),
                      "damaged_sha256": digest(encoded(damaged)),
                      "restored_sha256": digest(encoded(recovered)),
                      "restored_file_count": len(recovered["files"]),
                      "fixture_restore_verified": True, "damaged_source_preserved": True,
                      "system_snapshot_verified": False, "system_restore_verified": False,
                      "authorization_to_execute": False}
            return {**result, "drill_sha256": digest(encoded(result))}
