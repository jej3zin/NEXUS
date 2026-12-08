"""Real data-only backup/recovery in a disposable fixture, no host transaction."""
import os

import pytest

from nexus import developer_restore_drill as drill
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.local_update_config import _write
from test_developer_access import profile

TABLE = b"10 1 8:1 / / rw,relatime - ext4 /dev/sda1 rw\n"


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({drill.ACTION})))
    return root, owner, guardian


@pytest.fixture
def storage_probe(worker, monkeypatch):
    monkeypatch.setattr(drill, "mountinfo", lambda: TABLE)
    monkeypatch.setattr(drill, "path_storage", lambda *a: {
        "status": "observed", "filesystem": "ext4", "device": "8:1", "read_only": False})


def invoke(worker, confirm=lambda scope: True):
    return drill.restore_drill(worker[0], worker[2], confirm=confirm)


def clean(worker):
    assert not list(worker[0].parents[3].glob(".developer-restore-drill-*"))


def test_recovery_drill_real_backup_and_restore(worker, storage_probe):
    scopes = []
    result = invoke(worker, lambda scope: scopes.append(scope) or True)
    assert scopes == ["apps-restore-drill:private-data-fixture:backup-and-recover"]
    assert result["fixture_restore_verified"] is True
    assert result["damaged_source_preserved"] is True
    assert result["baseline_sha256"] == result["restored_sha256"]
    assert result["baseline_sha256"] != result["damaged_sha256"]
    assert result["restored_file_count"] == 3
    assert result["system_snapshot_verified"] is False
    assert result["system_restore_verified"] is False
    assert result["authorization_to_execute"] is False
    assert not worker[2].approvals
    clean(worker)


def test_refusal_before_any_filesystem_work(worker, monkeypatch):
    monkeypatch.setattr(drill, "mountinfo", lambda: pytest.fail("unapproved diagnostic"))
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, lambda scope: False)
    clean(worker)


def test_revocation_during_confirmation(worker, storage_probe):
    def revoke(scope):
        worker[1].set_stopped(True)
        worker[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(worker, revoke)
    clean(worker)


def test_revocation_during_recovery(worker, storage_probe, monkeypatch):
    real = drill.recover_config
    def revoke(*args):
        real(*args)
        worker[1].set_stopped(True)
    monkeypatch.setattr(drill, "recover_config", revoke)
    with pytest.raises(PermissionError):
        invoke(worker)
    clean(worker)


def test_corrupted_backup_refused(worker, storage_probe, monkeypatch):
    real = drill.snapshot_config
    def corrupt(source, destination, paths):
        result = real(source, destination, paths)
        (destination / "files/etc/fixture.conf").write_bytes(b"corrupt")
        return result
    monkeypatch.setattr(drill, "snapshot_config", corrupt)
    with pytest.raises(ValueError, match="digest mismatch"):
        invoke(worker)
    clean(worker)


@pytest.mark.parametrize("case", ["changed", "extra", "mode"])
def test_inexact_restoration_refused(worker, storage_probe, monkeypatch, case):
    real = drill.recover_config
    def corrupt(backup, restored, expected):
        real(backup, restored, expected)
        if case == "changed":
            (restored / "etc/fixture.conf").write_bytes(b"changed")
        elif case == "extra":
            _write(restored, "etc/extra", b"extra")
        else:
            (restored / "etc/fixture.conf").chmod(0o700)
    monkeypatch.setattr(drill, "recover_config", corrupt)
    with pytest.raises(ValueError):
        invoke(worker)
    clean(worker)


def test_incomplete_failure_simulation_refused(worker, storage_probe, monkeypatch):
    monkeypatch.setattr(drill, "simulate_failure", lambda *a: None)
    with pytest.raises(ValueError, match="simulation incomplete"):
        invoke(worker)
    clean(worker)


def test_mount_change_invalidates_drill(worker, storage_probe, monkeypatch):
    tables = iter([TABLE, TABLE + b"\n"])
    monkeypatch.setattr(drill, "mountinfo", lambda: next(tables))
    with pytest.raises(PermissionError, match="Mount table changed"):
        invoke(worker)
    clean(worker)


def test_read_only_location_refuses_drill(worker, storage_probe, monkeypatch):
    monkeypatch.setattr(drill, "path_storage", lambda *a: {
        "status": "observed", "read_only": True})
    with pytest.raises(PermissionError, match="Writable drill filesystem"):
        invoke(worker)
    clean(worker)


@pytest.mark.parametrize("case", ["symlink", "hardlink", "public-mode"])
def test_tree_manifest_refuses_unsafe_entries(tmp_path, case):
    root = tmp_path / "tree"
    root.mkdir(mode=0o700)
    _write(root, "original", b"data")
    if case == "symlink":
        (root / "extra").symlink_to(root / "original")
    elif case == "hardlink":
        os.link(root / "original", root / "extra")
    else:
        (root / "original").chmod(0o644)
    with pytest.raises((ValueError, PermissionError)):
        drill.tree_manifest(root)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native storage recovery rehearsal")
def test_native_private_restore_drill(worker):
    result = invoke(worker)
    assert result["fixture_restore_verified"] is True
    assert result["baseline_sha256"] == result["restored_sha256"]
    assert result["damaged_sha256"] != result["restored_sha256"]
    assert result["system_restore_verified"] is False
    assert result["authorization_to_execute"] is False
    clean(worker)
    print("NATIVE DEVELOPER PRIVATE DATA RESTORE DRILL: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, storage_probe, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(drill.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == drill.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, confirm=confirm)
    clean(worker)
