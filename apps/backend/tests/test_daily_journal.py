from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timezone
import sqlite3

from fastapi.testclient import TestClient
import pytest

from nexus import daily_journal
from nexus.agenda_scheduler import claim_due
from nexus.main import app
from nexus.schema import initialize_schema
from nexus.workspace_collections import validate_items

UTC = timezone.utc
BASE = "/api/v1/agenda/journal/"
DAY = {"day": "2026-03-08", "zone": "America/New_York"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(daily_journal, "clock", lambda: datetime(2026, 3, 10, 12, tzinfo=UTC))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        yield client


def test_journal_uses_civil_day_and_idempotent_save(client):
    with closing(sqlite3.connect(app.state.db)) as db, db:
        for index, timestamp in enumerate(("2026-03-08T04:59:59+00:00", "2026-03-08T05:00:00+00:00",
                                           "2026-03-09T03:59:59.999999+00:00", "2026-03-09T04:00:00+00:00")):
            db.execute("INSERT INTO learning_proposals VALUES (?,?,?,?,?,?,?,?,?)",
                       (str(index), "idea", "sensitive personal content", "private origin", 0.5, "proposed", timestamp, None, None))
    preview = client.post(BASE + "preview", json=DAY)
    assert preview.status_code == 200
    data = preview.json()
    assert "private origin" not in preview.text and "sensitive personal" not in preview.text
    learning = next(row for row in data["summary"]["sources"] if row["category"] == "learning")
    assert learning["count"] == 2 and data["summary"]["unavailable"] == ["developer"]
    body = {**DAY, "confirmed": True, "preview_digest": data["preview_digest"]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post(BASE + "save", json=body).json(), range(2)))
    assert sorted(r["created"] for r in results) == [False, True]
    assert len({r["entry_id"] for r in results}) == 1
    saved = client.post(BASE + "preview", json=DAY).json()["saved"]
    assert saved["current"]
    forget = {**DAY, "entry_id": saved["entry_id"], "removal_digest": saved["removal_digest"], "confirmed": True}
    assert client.post(BASE + "forget", json=forget).status_code == 200
    assert client.post(BASE + "save", json=body).status_code == 409
    assert client.post(BASE + "preview", json=DAY).json()["saved"] is None


def test_revoked_stale_and_expired_reviews(client, monkeypatch):
    first = client.post(BASE + "preview", json=DAY).json()
    assert all(row["count"] == 0 for row in first["summary"]["sources"])
    body = {**DAY, "confirmed": True, "preview_digest": first["preview_digest"]}
    app.state.core.guardian.set_stopped(True)
    assert client.post(BASE + "preview", json=DAY).status_code == 403
    app.state.core.guardian.set_stopped(False)
    assert client.post(BASE + "save", json=body).status_code == 409
    body["preview_digest"] = client.post(BASE + "preview", json=DAY).json()["preview_digest"]
    assert client.post(BASE + "save", json=body).status_code == 200
    today = {**DAY, "day": "2026-03-10"}
    live = client.post(BASE + "preview", json=today).json()
    assert not live["summary"]["complete"]
    assert client.post(BASE + "save", json={**today, "confirmed": True, "preview_digest": live["preview_digest"]}).status_code == 409
    assert client.post(BASE + "preview", json={**DAY, "profile": "someone-else"}).status_code == 422
    monkeypatch.setattr(daily_journal, "clock", lambda: datetime(2026, 4, 10, 12, tzinfo=UTC))
    daily_journal.startup_retention(app.state.db)
    assert client.post(BASE + "preview", json=DAY).status_code == 422
    with closing(sqlite3.connect(app.state.db)) as db:
        assert db.execute("SELECT count(*) FROM daily_journals").fetchone() == (0,)


def test_valid_civil_day_dst_length():
    at = datetime(2026, 11, 4, tzinfo=UTC)
    start, end = daily_journal.period(daily_journal.Day(day=date(2026, 11, 1), zone="America/New_York"), at)
    assert (end - start).total_seconds() == 25 * 3600


def test_commitment_dependencies_and_notifications(tmp_path):
    now = datetime(2026, 3, 1, 12, tzinfo=UTC)
    base = {"title": "Revisar", "date": "2026-03-01", "timezone": "UTC"}
    first = {**base, "id": "a"}
    second = {**base, "id": "b", "intention": "Conferir a entrega", "dependencies": ["a"], "reminder": True, "notify": True}
    for invalid in ([second], [dict(first, dependencies=["b"]), second],
                    [first, dict(second, state="completed", notify=False, reminder=False)],
                    [first, dict(second, state="cancelled")]):
        with pytest.raises(ValueError):
            validate_items("agenda", invalid)
    path = tmp_path / "db"
    initialize_schema(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO agenda_collection VALUES ('agenda',1,?,?)", (validate_items("agenda", [first, second]), now.isoformat()))
        assert claim_due(db, now) == 0
        db.execute("UPDATE agenda_collection SET items=?", (validate_items("agenda", [dict(first, state="completed"), second]),))
        assert claim_due(db, now) == 1
        assert claim_due(db, now) == 0


def test_journal_schema_migration(tmp_path):
    from nexus.schema import SCHEMA_VERSION, check_schema

    path = tmp_path / "migration.db"
    initialize_schema(path)

    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DROP TABLE daily_journals")
        db.execute("DROP TABLE daily_journal_control")
        db.execute("UPDATE schema_version SET version=15")
        db.execute("INSERT INTO autonomy_reviews VALUES (1, '{}')")

    initialize_schema(path)
    check_schema(path)

    with closing(sqlite3.connect(path)) as db:
        assert db.execute(
            "SELECT version FROM schema_version"
        ).fetchone() == (SCHEMA_VERSION,)

        assert db.execute(
            "SELECT * FROM autonomy_reviews"
        ).fetchall() == [(1, "{}")]

        assert db.execute(
            "SELECT generation FROM daily_journal_control"
        ).fetchone() == (0,)
