from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient

from nexus.main import app
from nexus.maintenance_check import database_report


def test_quick_check_handles_invalid_and_missing_files(tmp_path):
    missing = tmp_path / "missing.db"
    assert database_report(missing) == {"status": "unavailable", "schema": "not_checked"}
    assert not missing.exists()
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"invalid database")
    assert database_report(broken) == {"status": "needs_review", "schema": "not_checked"}
    assert broken.read_bytes() == b"invalid database"


def test_database_check_requires_authentication_and_guardian(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    route = "/api/v1/resources/database-check"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(route).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        report = client.get(route).json()
        assert report["status"] == report["schema"] == "ok"
        assert report["backup"]["estimated_bytes"] > 0
        assert report["backup"]["volume_free_bytes"] >= 0
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.get(route).status_code == 403


def test_database_report_distinguishes_sqlite_health_from_foundation_schema(tmp_path):
    path = tmp_path / "foreign.db"
    with sqlite3.connect(path) as database:
        database.execute("CREATE TABLE other (id INTEGER PRIMARY KEY)")
    assert database_report(path) == {"status": "ok", "schema": "needs_review"}


def test_managed_backup_requires_confirmation_and_guardian(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    route = "/api/v1/resources/database-backup"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(route, json={"confirmed": True}).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.post(route, json={"confirmed": False}).status_code == 403
        response = client.post(route, json={"confirmed": True})
        assert response.status_code == 201
        result = response.json()
        snapshot = Path(result["directory"]) / result["filename"]
        assert snapshot.parent == app.state.db.parent
        assert snapshot != app.state.db
        listing = "/api/v1/resources/database-backups"
        items = client.get(listing).json()["items"]
        assert [item["filename"] for item in items] == [snapshot.name]
        assert items[0]["bytes"] == snapshot.stat().st_size
        assert client.get(f"{listing}/{snapshot.name}/check").json() == {"status": "ok", "schema": "ok"}
        assert client.get(f"{listing}/nexus.db/check").status_code == 404
        assert snapshot.stat().st_mode & 0o777 == 0o600
        assert database_report(snapshot)["schema"] == "ok"
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.post(route, json={"confirmed": True}).status_code == 403
        assert client.get(listing).status_code == 403
        assert list(snapshot.parent.glob("backup-*.db")) == [snapshot]


def test_recovery_prepares_separate_copy_with_guardian_stopped(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        backup = client.post("/api/v1/resources/database-backup", json={"confirmed": True})
        assert backup.status_code == 201
        filename = backup.json()["filename"]
        path = f"/api/v1/resources/database-backups/{filename}/recover"
        assert client.post(path, json={"confirmed": False}).status_code == 403
        result = client.post(path, json={"confirmed": True})
        assert result.status_code == 201
        body = result.json()
        recovered = Path(body["directory"]) / body["filename"]
        assert recovered not in (app.state.db, recovered.with_name(filename))
        with sqlite3.connect(recovered.as_uri() + "?mode=ro", uri=True) as db:
            assert db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (1,)
        assert not app.state.core.guardian.status()["stopped"]
        assert client.post(path, json={"confirmed": True}).status_code == 409


def test_retention_preserves_latest_and_rejects_stale_preview(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    base = "/api/v1/resources/"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        for _ in range(2):
            assert client.post(base + "database-backup", json={"confirmed": True}).status_code == 201
        preview = base + "backup-retention/preview"
        remove = base + "backup-retention/remove"
        plan = client.post(preview, json={"keep": 1}).json()
        body = {"keep": 1, "revision": plan["revision"], "confirmed": True, "filename": plan["protected"][0]}
        assert client.post(remove, json=body).status_code == 409
        body["filename"] = plan["eligible"][0]["filename"]
        assert client.post(remove, json={**body, "confirmed": False}).status_code == 403
        assert client.post(base + "database-backup", json={"confirmed": True}).status_code == 201
        assert client.post(remove, json=body).status_code == 409
        body["revision"] = client.post(preview, json={"keep": 1}).json()["revision"]
        assert client.post(remove, json=body).json() == {"removed": body["filename"]}
        assert client.post(remove, json=body).status_code == 409
        assert len(client.get(base + "database-backups").json()["items"]) == 2
