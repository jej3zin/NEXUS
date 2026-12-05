"""Shared Guardian opt-in; test disposable private security storage only."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from nexus.guardian import Policy, RuntimeGuardian

POLICY = Policy(allowed=frozenset({"guardian.stop", "guardian.resume", "memory.read",
                                  "resources.read", "linux.diagnostics.read"}),
                approval_required=frozenset({"local_update.validate"}))


@pytest.fixture
def pair(tmp_path):
    path = tmp_path / "guardian.db"
    RuntimeGuardian(path, POLICY)
    path.chmod(0o600)
    return (RuntimeGuardian(path, POLICY, shared_control=True),
            RuntimeGuardian(path, POLICY, shared_control=True))


def test_shared_stop_resume_invalidates_epoch_and_grant(pair):
    owner, worker = pair
    grant = worker.approve("local_update.validate", "base:head")
    epoch, generation = worker.epoch, worker.stop_generation()
    owner.set_stopped(True)
    assert worker.status()["stopped"]
    with pytest.raises(PermissionError):
        worker.require("memory.read")
    owner.set_stopped(False)
    assert not worker.status()["stopped"]
    assert worker.epoch > epoch and worker.stop_generation() > generation
    with pytest.raises(PermissionError):
        worker.require("local_update.validate", scope="base:head", approval=grant)


def test_unobserved_stop_resume_invalidates_grant(pair):
    owner, worker = pair
    old = worker.epoch
    grant = worker.approve("local_update.validate", "base:head")
    owner.set_stopped(True)
    owner.set_stopped(False)
    assert worker.epoch > old
    with pytest.raises(PermissionError):
        worker.require("local_update.validate", scope="base:head", approval=grant)


def test_peer_process_stop_resume(pair):
    owner, worker = pair
    epoch = worker.epoch
    grant = worker.approve("local_update.validate", "base:head")
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-I", "-c",
        "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
        "from nexus.guardian import RuntimeGuardian, Policy; "
        "g=RuntimeGuardian(Path(sys.argv[2]), Policy(allowed=frozenset({'guardian.stop','guardian.resume'})),shared_control=True); "
        "g.set_stopped(True); g.set_stopped(False)",
        str(backend), str(owner.path)], check=True, timeout=10)
    assert worker.epoch > epoch
    with pytest.raises(PermissionError):
        worker.require("local_update.validate", scope="base:head", approval=grant)


def test_observation_publication_rejects_old_epoch(pair):
    owner, worker = pair
    epoch = worker.epoch
    owner.set_stopped(True)
    owner.set_stopped(False)
    with pytest.raises(PermissionError):
        with worker.observation_publication(epoch):
            pytest.fail("revoked observation published")


def test_local_mode_cannot_provide_shared_generation(tmp_path):
    guardian = RuntimeGuardian(tmp_path/"local.db", POLICY)
    with pytest.raises(PermissionError):
        guardian.stop_generation()


def test_shared_database_must_be_provisioned_and_private(tmp_path):
    path = tmp_path/"guardian.db"
    with pytest.raises(FileNotFoundError):
        RuntimeGuardian(path, POLICY, shared_control=True)
    RuntimeGuardian(path, POLICY)
    path.chmod(0o644)
    with pytest.raises(PermissionError):
        RuntimeGuardian(path, POLICY, shared_control=True)
    path.chmod(0o600)
    alias = tmp_path/"alias"
    os.link(path, alias)
    with pytest.raises(PermissionError):
        RuntimeGuardian(path, POLICY, shared_control=True)


def test_replaced_shared_database_fails_closed(pair):
    owner, worker = pair
    owner.path.rename(owner.path.with_suffix(".old"))
    RuntimeGuardian(owner.path, POLICY)
    owner.path.chmod(0o600)
    assert worker.status()["stopped"]
    with pytest.raises(PermissionError):
        worker.stop_generation()
    with pytest.raises(PermissionError):
        with worker.observation_publication(worker.epoch):
            pytest.fail("Replaced security storage accepted")
    with pytest.raises(PermissionError):
        worker.require("memory.read")
    assert RuntimeGuardian(owner.path, POLICY).audit() == []


def test_generation_regression_is_denied(pair):
    owner, worker = pair
    owner.set_stopped(True)
    owner.set_stopped(False)
    assert worker.stop_generation() > 0
    with sqlite3.connect(owner.path) as db:
        db.execute("DELETE FROM guardian_audit")
    assert worker.status()["stopped"]
    with pytest.raises(PermissionError):
        worker.stop_generation()


def test_unsafe_control_lock_blocks_resume(pair):
    owner, worker = pair
    owner.set_stopped(True)
    owner._control_path.unlink()
    owner._control_path.symlink_to(owner.path)
    with pytest.raises(OSError):
        owner.set_stopped(False)
    assert worker.status()["stopped"]


def test_shared_consumer_and_single_use_preserved(pair):
    _, worker = pair
    token = worker.approve("local_update.validate", "base:head", ttl=1)
    with pytest.raises(PermissionError):
        worker.require("local_update.validate", scope="base:head", approval=token,
                       consumer="research.document")
    with pytest.raises(PermissionError):
        worker.require("local_update.validate", scope="base:head", approval=token)


def test_generation_regression_stays_invalidated_after_audit_recovers(pair):
    owner, worker = pair
    owner.set_stopped(True)
    owner.set_stopped(False)
    old = worker.stop_generation()
    with sqlite3.connect(owner.path) as db:
        db.execute("DELETE FROM guardian_audit")
    assert worker.status()["stopped"]
    with sqlite3.connect(owner.path) as db:
        db.execute("INSERT INTO guardian_audit(id,timestamp,action,decision) VALUES(?,?,?,?)",
                   (old+1, "2026-12-05T00:00:00+00:00", "guardian.resume", "allow"))
    assert worker.status()["stopped"]
    with pytest.raises(PermissionError):
        worker.stop_generation()


def test_marker_only_stop_under_write_contention(pair):
    owner, worker = pair
    from contextlib import closing
    grant = worker.approve("local_update.validate", "base:head")
    with closing(sqlite3.connect(owner.path)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        owner.set_stopped(True)
        assert worker.status()["stopped"]
        writer.rollback()
    owner.set_stopped(False)
    assert not worker.status()["stopped"]
    with pytest.raises(PermissionError):
        worker.require("local_update.validate", scope="base:head", approval=grant)
