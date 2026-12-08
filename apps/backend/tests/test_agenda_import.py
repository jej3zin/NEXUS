from contextlib import closing
import json
import sqlite3

import pytest

from nexus.agenda_import import import_agenda
from nexus.schema import initialize_schema


@pytest.fixture
def databases(tmp_path):
    source = tmp_path / "legacy.db"
    destination = tmp_path / "foundation.db"
    with closing(sqlite3.connect(source)) as db, db:
        db.executescript("""
            CREATE TABLE scheduled_jobs (
                id TEXT PRIMARY KEY, title TEXT, description TEXT, job_type TEXT,
                recurrence TEXT, next_run_at TEXT, timezone_name TEXT, enabled INTEGER,
                created_at TEXT, last_run_at TEXT, run_count INTEGER, paused INTEGER
            );
            CREATE TABLE notifications (
                id TEXT PRIMARY KEY, job_id TEXT, title TEXT, message TEXT, created_at TEXT,
                read_at TEXT, severity TEXT
            );
            INSERT INTO scheduled_jobs VALUES (
                'reminder-1', 'Reunião', '', 'reminder', 'weekly', '2027-01-01T12:00:00+00:00',
                'America/Sao_Paulo', 1, '2026-11-30T12:00:00+00:00', NULL, 0, 1
            );
            INSERT INTO notifications VALUES (
                'notice-1', 'reminder-1', 'Reunião', '', '2026-11-30T12:00:00+00:00', NULL, 'info'
            );
        """)
    initialize_schema(destination)
    return source, destination


def test_import_preserves_pause_history_and_source(databases):
    source, destination = databases
    before = source.read_bytes()
    assert import_agenda(source, destination) == {"scheduled_jobs": 1, "notifications": 1}
    assert import_agenda(source, destination) == {"scheduled_jobs": 0, "notifications": 0}
    assert source.read_bytes() == before
    with closing(sqlite3.connect(destination)) as db:
        records = {kind: json.loads(payload) for kind, payload in db.execute(
            "SELECT kind, payload FROM agenda_legacy_import"
        )}
    assert records["scheduled_jobs"]["paused"] == 1
    assert records["scheduled_jobs"]["timezone_name"] == "America/Sao_Paulo"
    assert records["scheduled_jobs"]["priority"] == 3
    assert records["notifications"]["job_id"] == "reminder-1"


def test_incompatible_history_rolls_back_reminder_import(databases):
    source, destination = databases
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("DROP TABLE notifications")
    with pytest.raises(ValueError, match="notifications"):
        import_agenda(source, destination)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute(
            "SELECT name FROM sqlite_master WHERE name = 'agenda_legacy_import'"
        ).fetchone() is None


def test_desktop_api_requires_authorization_and_paginates(databases, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "profile"))
    source, _ = databases
    with closing(sqlite3.connect(source)) as db, db:
        db.executemany(
            """INSERT INTO notifications
            SELECT ?, job_id, title, message, created_at, read_at, severity
            FROM notifications WHERE id='notice-1'""",
            [(f"extra-{i:02}",) for i in range(50)],
        )
    base = "/api/v1/agenda/imported"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(f"{base}/scheduled_jobs").status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(f"{base}/scheduled_jobs").json() == {"items": [], "next": None}
        import_agenda(source, app.state.db)
        response = client.get(f"{base}/scheduled_jobs")
        assert response.status_code == 200, response.text
        assert response.json()["items"][0]["paused"] == 1
        assert any(row["action"] == "agenda.read" and row["decision"] == "allow"
                   for row in app.state.core.guardian.audit())
        first = client.get(f"{base}/notifications").json()
        assert len(first["items"]) == 50
        second = client.get(f"{base}/notifications", params={"after": first["next"]}).json()
        assert [item["id"] for item in second["items"]] == ["notice-1"]
        assert second["next"] is None
        app.state.core.guardian.set_stopped(True)
        assert client.get(f"{base}/notifications").status_code == 403


def test_import_is_inert_and_conflicting_source_rolls_back(databases):
    source, destination = databases
    import_agenda(source, destination)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute("SELECT count(*) FROM agenda_collection").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM agenda_deliveries").fetchone()[0] == 0
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("INSERT INTO scheduled_jobs SELECT 'another',title,description,job_type,recurrence,next_run_at,timezone_name,enabled,created_at,last_run_at,run_count,paused FROM scheduled_jobs")
        db.execute("UPDATE notifications SET message='changed'")
    with pytest.raises(ValueError, match="Conflicting legacy identifier"):
        import_agenda(source,destination)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute("SELECT count(*) FROM agenda_legacy_import").fetchone()[0] == 2


@pytest.mark.parametrize("mode", ["view","oversized","limit","same_database","trigger"])
def test_unsafe_archive_inputs_fail_closed(databases,monkeypatch,mode):
    from nexus import agenda_import as archive
    source,destination=databases
    if mode=="same_database":
        source=destination
    elif mode=="trigger":
        import_agenda(source,destination)
        with closing(sqlite3.connect(destination)) as db,db:
            db.execute("CREATE TRIGGER unexpected AFTER INSERT ON agenda_legacy_import BEGIN DELETE FROM agenda_collection; END")
    else:
        with closing(sqlite3.connect(source)) as db,db:
            if mode=="view":
                db.execute("ALTER TABLE notifications RENAME TO original_notifications")
                db.execute("CREATE VIEW notifications AS SELECT * FROM original_notifications")
            elif mode=="oversized":
                db.execute("UPDATE notifications SET message=?",("a"*archive.MAX_PAYLOAD_BYTES,))
            else:
                monkeypatch.setattr(archive,"MAX_RECORDS",1)
                db.execute("INSERT INTO notifications SELECT 'extra',job_id,title,message,created_at,read_at,severity FROM notifications")
    with pytest.raises(ValueError):
        import_agenda(source,destination)
    with closing(sqlite3.connect(destination)) as db:
        assert db.execute("SELECT count(*) FROM agenda_collection").fetchone()[0]==0
        if mode!="trigger":
            assert not db.execute("SELECT 1 FROM sqlite_schema WHERE name='agenda_legacy_import'").fetchone()


def test_archive_api_rechecks_policy_after_read(databases,tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    from nexus import agenda_api
    from nexus.guardian import Policy
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path/"revoked-profile"))
    source,_=databases
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        import_agenda(source,app.state.db)
        guardian=app.state.core.guardian
        original=agenda_api.check_archive
        def revoke(db):
            present=original(db)
            guardian.policy=Policy(allowed=guardian.policy.allowed-{"agenda.read"},
                                   approval_required=guardian.policy.approval_required)
            return present
        monkeypatch.setattr(agenda_api,"check_archive",revoke)
        response=client.get("/api/v1/agenda/imported/scheduled_jobs")
        assert response.status_code==403,response.text
        assert "Reunião" not in response.text
        assert any(row["action"]=="agenda.read" and row["decision"]=="deny"
                   for row in guardian.audit())
