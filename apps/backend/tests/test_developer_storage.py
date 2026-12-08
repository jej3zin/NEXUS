"""Storage diagnostics must never promote capability into rollback authority."""
import os
from pathlib import Path

import pytest

from nexus import developer_storage as storage
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile

TABLE = (
    b"10 1 8:1 / / rw,relatime - ext4 /dev/sda1 rw\n"
    b"11 10 8:2 /@home /home rw,relatime - btrfs /dev/sda2 rw\n"
    b"12 10 8:3 / /boot rw,relatime - vfat /dev/sda3 rw\n"
    b"13 10 8:1 /var /var rw,relatime - ext4 /dev/sda1 rw\n"
    b"14 11 8:2 /@space /home/a\\040b ro,relatime - btrfs /dev/sda2 rw\n"
)


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({storage.ACTION})))
    return root, owner, guardian


@pytest.fixture
def probe(worker, monkeypatch):
    monkeypatch.setattr(storage, "mountinfo", lambda: TABLE)
    calls = []
    def lookup(records, path):
        calls.append(path)
        value = str(path)
        if value in {"/efi", "/boot/efi"}:
            return {"status": "missing"}
        device = "8:3" if value == "/boot" else "8:1"
        return {"status": "observed", **storage.covering_mount(
            records, Path(value) if value in storage.SYSTEM_PATHS else Path("/"), device)}
    monkeypatch.setattr(storage, "path_storage", lookup)
    monkeypatch.setattr(storage, "tool_available", lambda name: name in {"lvs", "lvcreate"})
    return calls


def invoke(worker, confirm=lambda scope: True):
    return storage.inspect_storage(worker[0], worker[2], confirm=confirm)


def test_mount_parser_decodes_paths_and_nested_mounts():
    rows = storage.parse_mountinfo(TABLE)
    assert len(rows) == 5
    assert rows[-1]["mountpoint"] == "/home/a b"
    assert rows[-1]["read_only"] is True
    assert rows[1]["filesystem_root"] == "/@home"
    assert storage.covering_mount(rows, "/var/lib/pacman", "8:1")["mount_id"] == "13"
    assert storage.covering_mount(rows, "/home/a b/test", "8:2")["mount_id"] == "14"


@pytest.mark.parametrize("table", [
    b"", b"invalid\n", TABLE + TABLE,
    TABLE.replace(b"8:1", b"invalid"), TABLE.replace(b" / / ", b" / /absent "),
    TABLE.replace(b" /boot ", b" /../boot "), TABLE.replace(b"/home/a\\040b", b"/home/a\\012b"),
    TABLE.replace(b" - ext4 ", b" - invalid/fs "), TABLE + b"\xff",
])
def test_malformed_mount_table_denied(table):
    with pytest.raises(ValueError):
        storage.parse_mountinfo(table)


def test_mount_capacity_limits(monkeypatch):
    monkeypatch.setattr(storage, "MAX_MOUNTS", 1)
    with pytest.raises(ValueError):
        storage.parse_mountinfo(TABLE)
    monkeypatch.setattr(storage, "MAX_MOUNTINFO", 10)
    with pytest.raises(ValueError):
        storage.parse_mountinfo(TABLE)


def test_missing_and_ambiguous_mount_denied():
    records = storage.parse_mountinfo(TABLE)
    with pytest.raises(ValueError, match="No matching"):
        storage.covering_mount(records, "/usr", "99:99")
    records.append({**records[0], "mount_id": "99"})
    with pytest.raises(ValueError, match="Ambiguous"):
        storage.covering_mount(records, "/usr", "8:1")


def test_storage_diagnostic_warns_and_never_grants_authority(worker, probe):
    scopes = []
    result = invoke(worker, lambda scope: scopes.append(scope) or True)
    assert scopes == ["apps-storage:mountinfo:fixed-system-paths:read-only"]
    assert result["system_filesystems"] == ["ext4", "vfat"]
    assert result["system_mount_count"] == 3
    assert result["system_device_count"] == 2
    assert result["candidate_review"] == ["lvm-topology-review"]
    assert "multiple-system-devices" in result["warnings"]
    assert "journal-shares-system-device" in result["warnings"]
    assert "guardian-shares-system-device" in result["warnings"]
    assert result["snapshot_verified"] is False
    assert result["restore_verified"] is False
    assert result["authorization_to_execute"] is False
    assert result["read_only"] is True
    assert len(probe) == len(storage.SYSTEM_PATHS) + 3
    assert len(result["diagnostic_sha256"]) == 64
    assert not worker[2].approvals


def test_confirmation_required_before_mount_read(worker, monkeypatch):
    monkeypatch.setattr(storage, "mountinfo", lambda: pytest.fail("unapproved mount read"))
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, lambda scope: False)


def test_stop_resume_during_confirmation_denies_inspection(worker, probe):
    def revoke(scope):
        worker[1].set_stopped(True)
        worker[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(worker, revoke)
    assert not probe


def test_changed_mount_table_invalidates_result(worker, probe, monkeypatch):
    values = iter([TABLE, TABLE + b"\n"])
    monkeypatch.setattr(storage, "mountinfo", lambda: next(values))
    with pytest.raises(PermissionError, match="Mount table changed"):
        invoke(worker)


def test_revocation_during_inspection(worker, probe, monkeypatch):
    real = storage.path_storage
    def revoke(records, path):
        result = real(records, path)
        worker[1].set_stopped(True)
        return result
    monkeypatch.setattr(storage, "path_storage", revoke)
    with pytest.raises(PermissionError):
        invoke(worker)


def test_absent_tool_and_unobserved_path_never_certify(worker, probe, monkeypatch):
    monkeypatch.setattr(storage, "tool_available", lambda name: False)
    monkeypatch.setattr(storage, "path_storage", lambda *a: {"status": "missing"})
    result = invoke(worker)
    assert result["candidate_review"] == []
    assert "required-path-not-observed" in result["warnings"]
    assert "journal-storage-not-observed" in result["warnings"]
    assert result["restore_verified"] is False


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit read-only host storage diagnostic gate")
def test_native_host_storage_diagnostic(worker):
    result = invoke(worker)
    assert result["storage"]["/"]["status"] == "observed"
    assert result["system_device_count"] >= 1
    assert set(result["tools"]) == set(storage.TOOLS)
    assert result["snapshot_verified"] is False
    assert result["restore_verified"] is False
    assert result["authorization_to_execute"] is False
    # Do not disclose host mount names or filesystem paths in test logs.
    print("NATIVE DEVELOPER STORAGE DIAGNOSTIC: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_storage_specific_policy_required(worker, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(storage.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == storage.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    monkeypatch.setattr(storage, "mountinfo", lambda: pytest.fail("Unauthorized mount read"))
    confirm = (lambda scope: pytest.fail("Unauthorized confirmation")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, confirm)
