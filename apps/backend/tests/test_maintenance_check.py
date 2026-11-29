from fastapi.testclient import TestClient

from nexus.main import app
from nexus.maintenance_check import quick_check


def test_quick_check_handles_invalid_and_missing_files(tmp_path):
    missing = tmp_path / "missing.db"
    assert quick_check(missing) == "unavailable"
    assert not missing.exists()
    broken = tmp_path / "broken.db"
    broken.write_bytes(b"invalid database")
    assert quick_check(broken) == "needs_review"
    assert broken.read_bytes() == b"invalid database"


def test_database_check_requires_authentication_and_guardian(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    route = "/api/v1/resources/database-check"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(route).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.get(route).json() == {"status": "ok"}
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.get(route).status_code == 403
