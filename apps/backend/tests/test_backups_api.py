import sqlite3

from fastapi.testclient import TestClient

from nexus.main import app


def test_private_backups_are_verified_and_require_confirmation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    root = tmp_path / "nexus/foundation"
    endpoint = "/api/v1/backups"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(endpoint).status_code == 401
        client.headers["Authorization"] = "Bearer " + (root / "api-token").read_text()
        assert client.get(endpoint).json() == {"items": [], "schedule": "manual"}
        assert client.post(endpoint, json={"confirmed": False}).status_code == 403
        assert client.post(endpoint, json={"confirmed": "yes"}).status_code == 422
        assert not (root / "backups").exists()
        response = client.post(endpoint, json={"confirmed": True})
        assert response.status_code == 201
        snapshot = response.json()
        folder = root / "backups"
        path = folder / snapshot["name"]
        assert path.stat().st_mode & 0o777 == 0o600
        assert folder.stat().st_mode & 0o777 == 0o700
        assert snapshot["size"] == path.stat().st_size
        with sqlite3.connect(path) as copy:
            assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert client.get(endpoint).json() == {"items": [snapshot], "schedule": "manual"}
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.post(endpoint, json={"confirmed": True}).status_code == 403

def test_backup_does_not_follow_symlink(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    root = tmp_path / "nexus/foundation"
    target = tmp_path / "outside"
    target.mkdir(mode=0o700)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + (root / "api-token").read_text()
        (root / "backups").symlink_to(target, target_is_directory=True)
        assert client.get("/api/v1/backups").status_code == 503
        assert client.post("/api/v1/backups", json={"confirmed": True}).status_code == 503
        assert list(target.iterdir()) == []


def test_daily_and_weekly_schedules_are_deduplicated(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from nexus.backups_api import scheduled_backup

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    root = tmp_path / "nexus/foundation"
    endpoint = "/api/v1/backups"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + (root / "api-token").read_text()
        assert client.put(endpoint + "/schedule", json={"mode": "daily", "confirmed": False}).status_code == 403
        assert client.put(endpoint + "/schedule", json={"mode": "daily", "confirmed": True}).json() == {"schedule": "daily"}
        guardian = app.state.core.guardian
        now = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
        scheduled_backup(app.state.db, guardian, now=now)
        scheduled_backup(app.state.db, guardian, now=now)
        assert len(client.get(endpoint).json()["items"]) == 1
        assert client.put(endpoint + "/schedule", json={"mode": "weekly", "confirmed": True}).status_code == 200
        scheduled_backup(app.state.db, guardian, now=now)
        scheduled_backup(app.state.db, guardian, now=now)
        assert len(client.get(endpoint).json()["items"]) == 2
        guardian.set_stopped(True)
        scheduled_backup(app.state.db, guardian, now=datetime(2026, 12, 7, 12, tzinfo=timezone.utc))
        assert len(list((root / "backups").glob("*.db"))) == 2
