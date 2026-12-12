from contextlib import closing
import os
import sqlite3

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import open_guardian, provision_guardian
from nexus.local_credentials import backend_credential
from nexus.schema import initialize_schema

POLICY = Policy(allowed=frozenset({"guardian.stop", "guardian.resume", "memory.read"}),
                approval_required=frozenset({"local_update.validate"}))


@pytest.fixture
def paths(tmp_path):
    data, security = tmp_path/"foundation", tmp_path/"security"
    data.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    legacy = data/"nexus.db"
    initialize_schema(legacy)
    return security, legacy


def provision(paths):
    return provision_guardian(*paths, POLICY, confirmed_quiesced=True)


def test_migration_preserves_stop_audit_and_only_security_tables(paths):
    root, legacy = paths
    old = RuntimeGuardian(legacy, POLICY)
    old.require("memory.read")
    old.set_stopped(True)
    original = old.audit()
    new = provision(paths)
    assert new.shared_control and new.status()["stopped"]
    assert new.audit() == original
    assert old.audit() == original
    assert (root/"migration.lock").read_bytes() == b"1"
    assert new.path.stat().st_mode & 0o777 == 0o600
    with closing(sqlite3.connect(new.path)) as db:
        assert set(row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")) == {
            "guardian_state", "guardian_audit"}


def test_running_profile_requires_explicit_resume_and_old_grants_do_not_transfer(paths):
    root, legacy = paths
    old = RuntimeGuardian(legacy, POLICY)
    token = old.approve("local_update.validate", "candidate")
    new = provision(paths)
    assert new.status()["stopped"]
    assert not new.approvals
    with pytest.raises(PermissionError):
        new.approve("local_update.validate", "candidate")
    new.set_stopped(False)
    with pytest.raises(PermissionError):
        new.require("local_update.validate", scope="candidate", approval=token)


def test_marker_only_stop_preserved(paths):
    _, legacy = paths
    old = RuntimeGuardian(legacy, POLICY)
    with closing(sqlite3.connect(legacy)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        old.set_stopped(True)
        assert writer.execute("SELECT stopped FROM guardian_state").fetchone() == (0,)
        writer.rollback()
    new = provision(paths)
    assert new.status()["stopped"] and new.stop_generation() > 0


def test_live_backend_lease_blocks_migration(paths):
    root, legacy = paths
    with backend_credential(legacy.parent, serving=True):
        with pytest.raises(BlockingIOError):
            provision(paths)
    assert list(root.iterdir()) == []
    assert provision(paths).status()["stopped"]


def test_explicit_confirmation_required(paths):
    root, legacy = paths
    with pytest.raises(PermissionError):
        provision_guardian(root, legacy, POLICY)
    assert list(root.iterdir()) == []


def test_no_reset_or_remigration(paths):
    root, legacy = paths
    new = provision(paths)
    new.set_stopped(False)
    generation = new.stop_generation()
    with pytest.raises(FileExistsError):
        provision(paths)
    legacy.unlink()
    reopened = open_guardian(root, POLICY)
    assert not reopened.status()["stopped"]
    assert reopened.stop_generation() == generation
    new.path.unlink()
    with pytest.raises(FileNotFoundError):
        open_guardian(root, POLICY)
    assert not new.path.exists()


def test_incomplete_migration_never_adopted(paths):
    root, _ = paths
    new = provision(paths)
    (root/"migration.lock").write_bytes(b"")
    with pytest.raises(PermissionError):
        open_guardian(root, POLICY)
    with pytest.raises(FileExistsError):
        provision(paths)
    assert new.path.exists()


def test_missing_schema_never_publishes(paths):
    root, legacy = paths
    with closing(sqlite3.connect(legacy)) as db, db:
        db.execute("DROP TABLE guardian_audit")
    with pytest.raises(ValueError, match="schema"):
        provision(paths)
    assert not (root/"guardian.db").exists()
    assert not list(root.glob(".guardian-*"))


def test_insecure_and_rollback_locations_rejected(paths):
    root, legacy = paths
    inside = legacy.parent/"security"
    inside.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="independent"):
        provision_guardian(inside, legacy, POLICY, confirmed_quiesced=True)
    root.chmod(0o755)
    with pytest.raises(PermissionError):
        provision(paths)
    root.chmod(0o700)
    (root/"migration.lock").symlink_to(legacy)
    with pytest.raises(OSError):
        provision(paths)


def test_hardlinked_security_database_rejected(paths):
    root, _ = paths
    new = provision(paths)
    os.link(new.path, root/"alias")
    with pytest.raises(PermissionError):
        open_guardian(root, POLICY)


def test_interrupted_publication_requires_review(paths, monkeypatch):
    root, _ = paths
    real = os.fsync
    def fail_after_database_publication(fd):
        if (root/"guardian.db").exists():
            raise OSError("injected directory sync failure")
        return real(fd)
    monkeypatch.setattr(os, "fsync", fail_after_database_publication)
    with pytest.raises(OSError):
        provision(paths)
    assert (root/"guardian.db").exists()
    assert (root/"migration.lock").read_bytes() == b""
    with pytest.raises(PermissionError):
        open_guardian(root, POLICY)
    with pytest.raises(FileExistsError):
        provision(paths)



def test_delete_contention_fails_closed_and_records_classification(paths, caplog):
    guardian = provision(paths)
    guardian.set_stopped(False)
    original = guardian.stop_generation()
    token = guardian.approve("local_update.validate", "candidate")
    with closing(sqlite3.connect(guardian.path)) as writer:
        writer.execute("BEGIN EXCLUSIVE")
        assert guardian.status()["stopped"]
        assert guardian.status()["stopped"]
        writer.rollback()
    diagnostics = [r for r in caplog.records
                   if r.getMessage().startswith("Shared Guardian unavailable:")]
    assert len(diagnostics) == 1
    assert "OperationalError" in diagnostics[0].getMessage()
    assert "sqlite_code=5" in diagnostics[0].getMessage()
    assert not guardian.status()["stopped"]
    assert guardian.stop_generation() == original
    with pytest.raises(PermissionError):
        guardian.require("local_update.validate", scope="candidate", approval=token)


def test_wal_without_schema_change_supports_concurrent_snapshot(paths):
    root, _ = paths
    guardian = provision(paths)
    guardian.set_stopped(False)
    original = guardian.stop_generation()
    with closing(sqlite3.connect(guardian.path)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        assert db.execute("PRAGMA index_list(guardian_audit)").fetchall() == []
    # Reopen with the unchanged canonical two-table storage validator.
    peer = open_guardian(root, POLICY)
    with closing(sqlite3.connect(guardian.path)) as writer:
        writer.execute("BEGIN EXCLUSIVE")
        RuntimeGuardian._audit(writer, "memory.read", "allow")
        assert peer.status() == {"stopped": False}
        assert peer.stop_generation() == original
        writer.rollback()
    assert peer.stop_generation() == original
    with closing(sqlite3.connect(guardian.path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def test_wal_marker_stop_during_uncommitted_writer_revokes_approval(paths):
    root, _ = paths
    guardian = provision(paths)
    guardian.set_stopped(False)
    with closing(sqlite3.connect(guardian.path)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    peer = open_guardian(root, POLICY)
    token = peer.approve("local_update.validate", "candidate")
    with closing(sqlite3.connect(guardian.path)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        RuntimeGuardian._audit(writer, "memory.read", "allow")
        guardian.set_stopped(True)
        assert (root / "guardian.db.guardian-stop").is_file()
        assert peer.status()["stopped"]
        writer.rollback()
    assert peer.status()["stopped"]
    # Denial itself is audited; avoid expecting a second concurrent write
    # to succeed while the test deliberately holds the writer lock.
    with pytest.raises(PermissionError):
        peer.require("local_update.validate", scope="candidate", approval=token)
    guardian.set_stopped(False)
    assert not peer.status()["stopped"]
    with pytest.raises(PermissionError):
        peer.require("local_update.validate", scope="candidate", approval=token)



def test_explicit_wal_maintenance_preserves_schema_and_audit(paths):
    from nexus.guardian_storage import enable_wal_quiesced
    root, _ = paths
    guardian = provision(paths)
    guardian.set_stopped(False)
    guardian.require("memory.read")
    original = guardian.audit()
    generation = guardian.stop_generation()
    info = guardian.path.stat()
    with pytest.raises(PermissionError, match="confirmation"):
        enable_wal_quiesced(root)
    result = enable_wal_quiesced(root, confirmed_quiesced=True)
    assert result == {"previous_mode": "delete", "journal_mode": "wal",
                      "audit_rows": len(original), "generation": generation,
                      "integration_allowed": False}
    new = open_guardian(root, POLICY)
    assert new.audit() == original
    assert new.stop_generation() == generation
    assert not new.status()["stopped"]
    after = new.path.stat()
    assert (after.st_dev, after.st_ino) == (info.st_dev, info.st_ino)
    assert enable_wal_quiesced(root, confirmed_quiesced=True)["previous_mode"] == "wal"
    with closing(sqlite3.connect(new.path)) as db:
        assert db.execute("PRAGMA synchronous").fetchone()[0] >= 2
        assert db.execute("PRAGMA index_list(guardian_audit)").fetchall() == []


def test_wal_maintenance_refuses_stopped_or_busy_security(paths):
    from nexus.guardian_storage import enable_wal_quiesced
    root, _ = paths
    guardian = provision(paths)
    with pytest.raises(PermissionError, match="stopped"):
        enable_wal_quiesced(root, confirmed_quiesced=True)
    guardian.set_stopped(False)
    with closing(sqlite3.connect(guardian.path)) as writer:
        writer.execute("BEGIN EXCLUSIVE")
        with pytest.raises(sqlite3.OperationalError):
            enable_wal_quiesced(root, confirmed_quiesced=True)
        writer.rollback()
    with closing(sqlite3.connect(guardian.path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    assert not guardian.status()["stopped"]


def test_wal_maintenance_rejects_unknown_schema_and_sidecars(paths):
    from nexus.guardian_storage import enable_wal_quiesced
    root, _ = paths
    guardian = provision(paths)
    guardian.set_stopped(False)
    sidecar = root / "guardian.db-wal"
    sidecar.symlink_to(guardian.path)
    with pytest.raises(ValueError, match="Canonical"):
        enable_wal_quiesced(root, confirmed_quiesced=True)
    sidecar.unlink()
    with closing(sqlite3.connect(guardian.path)) as db, db:
        db.execute("CREATE INDEX unexpected ON guardian_audit(id)")
    with pytest.raises(ValueError, match="Unexpected"):
        enable_wal_quiesced(root, confirmed_quiesced=True)
    with closing(sqlite3.connect(guardian.path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
