from fastapi.testclient import TestClient
from nexus.main import app

def test_health(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "version": "0.1.0", "database": "ok"}
    assert (tmp_path / "nexus/nexus.db").is_file()
