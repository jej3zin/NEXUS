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
