from fastapi.testclient import TestClient
from nexus.main import app

def test_health(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/health").status_code == 401
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "version": "1.1.0", "database": "ok"}
    assert (tmp_path / "nexus/foundation/nexus.db").is_file()

def test_missing_database(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/health").status_code == 401
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        (tmp_path / "nexus/foundation/nexus.db").unlink()
        assert client.get("/health").status_code == 503
        assert not (tmp_path / "nexus/foundation/nexus.db").exists()

def test_incompatible_schema(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/health").status_code == 401
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        with closing(sqlite3.connect(tmp_path / "nexus/foundation/nexus.db")) as db, db:
            db.execute("INSERT INTO schema_version VALUES (99)")
        assert client.get("/health").status_code == 503

def test_local_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/health").status_code == 401
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400
        assert client.get("/health", headers={"Origin": "https://evil.example"}).status_code == 403
        assert client.get("/docs").status_code == 404


def test_startup_rejects_incompatible_schema_without_modifying_database(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing
    import pytest
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "nexus/foundation/nexus.db"
    path.parent.mkdir(parents=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (99)")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="Unsupported Foundation schema"):
        with TestClient(app, base_url="http://127.0.0.1"):
            pass
    assert path.read_bytes() == before
