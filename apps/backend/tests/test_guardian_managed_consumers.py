"""Exercise security consumers against disposable, independent Guardian storage."""
from contextlib import closing
from datetime import datetime, timezone
import sqlite3

import pytest
from fastapi.testclient import TestClient

from nexus.database_backup import copy_database
from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import provision_guardian, open_guardian
from nexus.home_timeline import recent_events
from nexus.main import app
from nexus.schema import initialize_schema


POLICY = Policy(allowed=frozenset({"guardian.stop", "guardian.resume", "guardian.read",
    "memory.read", "memory.write", "resources.read", "linux.diagnostics.read",
    "maintenance.backup.create", "maintenance.backup.recover", "maintenance.backup.prune"}))


@pytest.fixture
def stores(tmp_path):
    profile, security = tmp_path/"profile", tmp_path/"security"
    profile.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    data = profile/"nexus.db"
    initialize_schema(data)
    guardian = provision_guardian(security, data, POLICY, confirmed_quiesced=True)
    guardian.set_stopped(False)
    return data, guardian


def test_timeline_reads_authoritative_security_not_legacy_copy(stores):
    data, guardian = stores
    with closing(sqlite3.connect(data)) as db, db:
        now = datetime.now(timezone.utc).isoformat()
        db.execute("INSERT INTO guardian_audit(timestamp,action,decision) VALUES(?,?,?)",
                   (now, "legacy.fixture", "deny"))
        db.execute("INSERT INTO memories VALUES (?,?,?,?)", ("memory1", "secret", "user", now))
    guardian.require("memory.write")
    rows = recent_events(data, guardian_path=guardian.path)
    assert any(row["action"] == "memory.write:allow" for row in rows)
    assert any(row["id"] == "memory:memory1" for row in rows)
    assert "legacy.fixture" not in str(rows) and "secret" not in str(rows)


def test_data_only_snapshot_is_stopped_without_mutating_security(stores):
    data, guardian = stores
    generation = guardian.stop_generation()
    snapshot = data.with_name("backup.db")
    copy_database(data, snapshot, independent_security=True)
    with closing(sqlite3.connect(snapshot)) as db:
        assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)
    with closing(sqlite3.connect(data)) as db:
        assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (0,)
    assert guardian.stop_generation() == generation
    assert not guardian.status()["stopped"]


def test_restoring_data_does_not_restore_shared_security(stores):
    data, guardian = stores
    snapshot = data.with_name("backup.db")
    copy_database(data, snapshot, independent_security=True)
    guardian.set_stopped(True)
    generation = guardian.stop_generation()
    copy_database(snapshot, data.with_name("recovery.db"), recovery_copy=True)
    reopened = open_guardian(guardian.path.parent, POLICY)
    assert reopened.status()["stopped"]
    assert reopened.stop_generation() == generation


def test_publication_denies_peer_revocation_even_after_resume(stores):
    _, guardian = stores
    peer = open_guardian(guardian.path.parent, POLICY)
    epoch = guardian.epoch
    peer.set_stopped(True)
    peer.set_stopped(False)
    with pytest.raises(PermissionError):
        with guardian.authorized_publication(epoch, ("maintenance.backup.create",)):
            pytest.fail("Revoked publication")


def test_publication_requires_current_explicit_allow(stores):
    _, guardian = stores
    for actions in ((), ("local_update.validate",), ("unknown",)):
        with pytest.raises(PermissionError):
            with guardian.authorized_publication(guardian.epoch, actions):
                pytest.fail("Unauthorized publication")


def test_managed_consumers_api_with_disposable_store(stores, tmp_path, monkeypatch):
    _, guardian = stores
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path/"app"))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    # Exercise consumers only. Normal startup stays unchanged until the
    # managed launcher/controller migration is reconciled.
    with TestClient(app, base_url="http://127.0.0.1") as client:
        previous = app.state.core.guardian
        app.state.core.guardian = guardian
        try:
            client.headers["Authorization"] = "Bearer " + app.state.token
            route = "/api/v1/resources/"
            result = client.post(route+"database-backup", json={"confirmed": True})
            assert result.status_code == 201
            backup = app.state.db.parent/result.json()["filename"]
            with closing(sqlite3.connect(backup)) as db:
                assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)
            assert client.post(route+"database-backups/"+backup.name+"/recover",
                               json={"confirmed": True}).status_code == 201
            guardian.require("memory.write")
            timeline = client.get("/api/v1/home/timeline")
            assert timeline.status_code == 200
            assert any(row["action"] == "memory.write:allow" for row in timeline.json()["events"])
            peer = open_guardian(guardian.path.parent, POLICY)
            peer.set_stopped(True)
            assert client.post(route+"database-backup", json={"confirmed": True}).status_code == 403
            assert client.get("/api/v1/home/timeline").status_code == 200
        finally:
            app.state.core.guardian = previous


def test_timeline_does_not_fall_back_when_security_missing(stores):
    data, guardian = stores
    guardian.path.unlink()
    with pytest.raises(sqlite3.Error):
        recent_events(data, guardian_path=guardian.path)
