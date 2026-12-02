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
