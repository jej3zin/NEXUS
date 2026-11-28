from fastapi.testclient import TestClient
from nexus.main import app

def test_health(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "version": "0.1.0", "database": "ok"}
    assert (tmp_path / "nexus/foundation/nexus.db").is_file()

def test_missing_database(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        (tmp_path / "nexus/foundation/nexus.db").unlink()
        assert client.get("/health").status_code == 503
        assert not (tmp_path / "nexus/foundation/nexus.db").exists()

def test_incompatible_schema(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        with closing(sqlite3.connect(tmp_path / "nexus/foundation/nexus.db")) as db, db:
            db.execute("INSERT INTO schema_version VALUES (2)")
        assert client.get("/health").status_code == 503

def test_local_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400
        assert client.get("/health", headers={"Origin": "https://evil.example"}).status_code == 403
        assert client.get("/docs").status_code == 404
