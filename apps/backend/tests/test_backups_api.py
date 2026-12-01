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
        assert client.get(endpoint).json() == {"items": []}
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
        assert client.get(endpoint).json() == {"items": [snapshot]}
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
