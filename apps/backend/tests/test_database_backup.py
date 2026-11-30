from contextlib import closing
import sqlite3
import stat
import subprocess
import sys

import pytest

from nexus.database_backup import copy_database


def test_snapshot_and_restore_include_committed_wal_only(tmp_path):
    source = tmp_path / "nexus.db"
    backup = tmp_path / "backup.db"
    restored = tmp_path / "restored.db"
    with closing(sqlite3.connect(source)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        writer.execute("INSERT INTO schema_version VALUES (1)")
        writer.execute("CREATE TABLE records (name TEXT)")
        writer.execute("INSERT INTO records VALUES ('committed')")
        writer.commit()
        writer.execute("INSERT INTO records VALUES ('pending')")
        copy_database(source, backup)

    copy_database(backup, restored)
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert stat.S_IMODE(restored.stat().st_mode) == 0o600
    with closing(sqlite3.connect(restored)) as database:
        assert database.execute("SELECT name FROM records").fetchall() == [("committed",)]


def test_snapshot_preserves_existing_destination(tmp_path):
    source = tmp_path / "source.db"
    source.touch()
    destination = tmp_path / "existing.db"
    destination.write_bytes(b"keep this")
    with pytest.raises(FileExistsError):
        copy_database(source, destination)
    assert destination.read_bytes() == b"keep this"


@pytest.mark.parametrize("contents", [b"invalid database", b""])
def test_failed_snapshot_does_not_publish_a_file(tmp_path, contents):
    source = tmp_path / "source.db"
    source.write_bytes(contents)
    destination = tmp_path / "failed.db"
    with pytest.raises(sqlite3.DatabaseError):
        copy_database(source, destination)
    assert set(tmp_path.iterdir()) == {source}


def test_recover_committed_wal_after_writer_terminates_abruptly(tmp_path):
    source = tmp_path / "nexus.db"
    snapshot = tmp_path / "backup.db"
    writer = subprocess.run(
        [sys.executable, "-c", """
import os
import sqlite3
import sys

connection = sqlite3.connect(sys.argv[1])
connection.execute("PRAGMA journal_mode=WAL")
connection.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
connection.execute("INSERT INTO schema_version VALUES (1)")
connection.execute("CREATE TABLE records (name TEXT)")
connection.execute("INSERT INTO records VALUES ('committed')")
connection.commit()
connection.execute("INSERT INTO records VALUES ('pending')")
os._exit(73)
""", str(source)],
        timeout=5,
        check=False,
    )
    assert writer.returncode == 73
    assert source.with_name("nexus.db-wal").stat().st_size > 0

    copy_database(source, snapshot)
    with closing(sqlite3.connect(snapshot)) as database:
        assert database.execute("SELECT name FROM records").fetchall() == [("committed",)]
        assert database.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def test_snapshot_rejects_newer_schema_and_cleans_up(tmp_path):
    source = tmp_path / "nexus.db"
    destination = tmp_path / "backup.db"
    with closing(sqlite3.connect(source)) as database, database:
        database.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        database.execute("INSERT INTO schema_version VALUES (99)")
    with pytest.raises(ValueError, match="Unsupported Foundation schema"):
        copy_database(source, destination)
    assert set(tmp_path.iterdir()) == {source}


def test_snapshot_timeout_cleans_up(tmp_path, monkeypatch):
    source = tmp_path / "nexus.db"
    destination = tmp_path / "backup.db"
    with closing(sqlite3.connect(source)) as database, database:
        database.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        database.execute("INSERT INTO schema_version VALUES (1)")

    times = iter([0, 31])
    monkeypatch.setattr("nexus.database_backup.monotonic", lambda: next(times))
    with pytest.raises(TimeoutError, match="exceeded its time limit"):
        copy_database(source, destination)
    assert set(tmp_path.iterdir()) == {source}


def test_foundation_starts_with_restored_database(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app

    original_data = tmp_path / "original"
    restored_data = tmp_path / "restored"
    monkeypatch.setenv("XDG_DATA_HOME", str(original_data))
    with TestClient(app, base_url="http://127.0.0.1") as original:
        original.headers["Authorization"] = "Bearer " + app.state.token
        assert original.post(
            "/api/v1/memories", json={"content": "Persisted before backup"}
        ).status_code == 201

    snapshot = tmp_path / "backup.db"
    copy_database(original_data / "nexus/foundation/nexus.db", snapshot)
    destination = restored_data / "nexus/foundation/nexus.db"
    destination.parent.mkdir(parents=True)
    copy_database(snapshot, destination)
    assert not destination.with_name("api-token").exists()

    monkeypatch.setenv("XDG_DATA_HOME", str(restored_data))
    with TestClient(app, base_url="http://127.0.0.1") as restored:
        restored.headers["Authorization"] = "Bearer " + app.state.token
        assert restored.get("/health").json()["database"] == "ok"
        # Restored Foundation data is not independent Guardian authorization.
        assert restored.get("/api/v1/guardian/status").json() == {"stopped": True}
        assert restored.get("/api/v1/memories/export").status_code == 403
        assert restored.post("/api/v1/guardian/resume").json() == {"stopped": False}
        response = restored.get("/api/v1/memories/export")
        assert response.status_code == 200
        assert [item["content"] for item in response.json()] == ["Persisted before backup"]


def test_snapshot_preserves_guardian_stop_marker(tmp_path):
    from nexus.guardian import Policy, RuntimeGuardian
    from nexus.schema import initialize_schema

    path = tmp_path / "nexus.db"
    snapshot = tmp_path / "snapshot.db"
    initialize_schema(path)
    policy = Policy(frozenset({"guardian.stop"}))
    guardian = RuntimeGuardian(path, policy)
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        guardian.set_stopped(True)
        writer.rollback()
    copy_database(path, snapshot)
    assert RuntimeGuardian(snapshot, policy).status() == {"stopped": True}
