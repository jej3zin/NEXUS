from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
import json
import sqlite3

from fastapi.testclient import TestClient
import pytest

from nexus.agenda_events import AgendaEvent
from nexus.agenda_scheduler import claim_due
from nexus.main import app
from nexus.schema import initialize_schema


def test_local_civil_day_and_occurrence_boundaries():
    event = AgendaEvent(id="one", title="Consulta", date="2026-03-01", timezone="America/New_York",
                        repeat={"frequency": "weekly", "count": 3}, reminder=True, notify=True)
    assert event.due(datetime(2026, 3, 8, 4, 59, tzinfo=UTC)) is None
    assert event.due(datetime(2026, 3, 8, 5, tzinfo=UTC)) == "2026-03-08"
    assert event.due(datetime(2026, 3, 15, 4, tzinfo=UTC)) == "2026-03-15"
    assert event.due(datetime(2026, 3, 22, 4, tzinfo=UTC)) is None


def test_concurrent_sessions_claim_once(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    item = {"id": "one", "title": "Consulta", "date": "2026-03-01", "timezone": "UTC",
            "notify": True, "reminder": True}
    now = datetime(2026, 3, 1, 12, tzinfo=UTC)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO agenda_collection VALUES ('agenda',1,?,?)", (json.dumps([item]), now.isoformat()))

    def claim(_):
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return claim_due(db, now)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(claim, range(2))) == [0, 1]
    assert claim(0) == 0


def test_session_expires_after_stop_and_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        base = "/api/v1/agenda/reminders/"
        assert client.post(base + "start", json={"confirmed": False}).status_code == 403
        observed = client.post(base + "start", json={"confirmed": True}).json()
        assert client.post(base + "claim", json=observed).json() == {"due": 0}
        app.state.core.guardian.set_stopped(True)
        app.state.core.guardian.set_stopped(False)
        assert client.post(base + "claim", json=observed).status_code == 403


@pytest.mark.parametrize("invalid", [
    {"timezone": "../UTC"}, {"date": "2026-02-30"}, {"notify": 1},
    {"date": "2099-12-31", "repeat": {"frequency": "weekly", "count": 2}},
])
def test_reject_invalid_event(invalid):
    with pytest.raises(ValueError):
        AgendaEvent.model_validate({"id": "one", "title": "Evento", "date": "2026-03-01", "timezone": "UTC", **invalid})


def test_background_recovery_history_pause_and_restart(tmp_path, monkeypatch):
    from datetime import timedelta

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    base = "/api/v1/agenda/reminders/"
    yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        event = {"id":"recent","title":"Personal","timezone":"UTC","date":yesterday,"notify":True,"reminder":True}
        assert client.put("/api/v1/workspace/collections/agenda", json={"expected_revision":0,"items":[event]}).status_code == 200
        session = client.post(base+"start", json={"confirmed":True,"background":True}).json()
        worker = app.state.agenda_scheduler
        worker.tick()
        assert client.post(base+"history", json={}).json() == []
        client.post(base+"start", json={"confirmed":True,"background":True,"recovery":"past_week"}).raise_for_status()
        worker.tick()
        worker.tick()
        rows = client.post(base+"history", json={}).json()
        assert [(r["event"],r["day"]) for r in rows] == [("recent",yesterday)]
        assert "Personal" not in str(rows)
        assert client.post(base+"claim", json=session).json() == {"due":1}
        assert client.post(base+"claim", json=session).json() == {"due":0}
        assert client.post(base+"pause", json=session).json() == {"paused":True}
        assert client.post(base+"claim", json=session).status_code == 403
        replacement = client.post(base+"start", json={"confirmed":True,"background":True}).json()
        assert session != replacement
    assert not worker.thread.is_alive()
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.post(base+"status", json={}).json()["session"] is None
        assert client.post(base+"claim", json=replacement).status_code == 403
        assert len(client.post(base+"history", json={}).json()) == 1


def test_project_task_reminder_waits_for_dependency(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        task = {"key":"prepare","title":"Prepare","acceptance":"Checked","depends_on":[],"kind":"manual","arguments":{}}
        project = client.post("/api/v1/projects", json={"objective":"Plan","tasks":[task,dict(task,key="finish",depends_on=["prepare"])]})
        project.raise_for_status()
        ident = project.json()["id"]
        path = "/api/v1/projects/"+ident
        client.post(path+"/control/approve", json={"confirmed":True}).raise_for_status()
        event = {"id":"task","title":"Finish","timezone":"UTC","date":datetime.now(UTC).date().isoformat(),
                 "notify":True,"reminder":True,"projectId":ident,"taskKey":"finish"}
        client.put("/api/v1/workspace/collections/agenda", json={"expected_revision":0,"items":[event]}).raise_for_status()
        base = "/api/v1/agenda/reminders/"
        session = client.post(base+"start", json={"confirmed":True}).json()
        assert client.post(base+"claim", json=session).json() == {"due":0}
        client.post(path+"/tasks/prepare/accept", json={"confirmed":True,"note":"Checked"}).raise_for_status()
        assert client.post(base+"claim", json=session).json() == {"due":1}


@pytest.mark.parametrize("action", ["agenda.notify", "projects.read"])
@pytest.mark.parametrize("background", [False, True])
def test_recurring_claim_rolls_back_when_policy_changes(tmp_path, monkeypatch, action, background):
    from dataclasses import replace
    from nexus import agenda_scheduler

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    base = "/api/v1/agenda/reminders/"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        event = {"id": "due", "title": "Synthetic", "timezone": "UTC",
                 "date": datetime.now(UTC).date().isoformat(),
                 "notify": True, "reminder": True}
        client.put("/api/v1/workspace/collections/agenda",
                   json={"expected_revision": 0, "items": [event]}).raise_for_status()
        session = client.post(base + "start", json={"confirmed": True, "background": background}).json()
        worker = app.state.agenda_scheduler
        guardian = worker.guardian
        original_policy = guardian.policy
        original_claim = agenda_scheduler.claim_due
        epoch = guardian.epoch

        def revoke_after_claim(*args, **kwargs):
            count = original_claim(*args, **kwargs)
            assert count == 1
            guardian.policy = replace(original_policy, allowed=original_policy.allowed - {action})
            return count

        monkeypatch.setattr(agenda_scheduler, "claim_due", revoke_after_claim)
        if background:
            worker.tick()
        else:
            assert client.post(base + "claim", json=session).status_code == 403
        assert guardian.epoch == epoch
        assert worker.session is None and worker.pending == 0 and not worker.background
        with closing(sqlite3.connect(worker.path)) as db:
            assert db.execute("SELECT COUNT(*) FROM agenda_deliveries").fetchone()[0] == 0

        guardian.policy = original_policy
        monkeypatch.setattr(agenda_scheduler, "claim_due", original_claim)
        assert client.post(base + "claim", json=session).status_code == 403
        fresh = client.post(base + "start", json={"confirmed": True}).json()
        assert fresh != session
        assert client.post(base + "claim", json=fresh).json() == {"due": 1}
        assert client.post(base + "claim", json=fresh).json() == {"due": 0}
