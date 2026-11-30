import sqlite3

from fastapi.testclient import TestClient
import pytest

from nexus.main import app


def test_guardian_audit_filters_before_applying_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    route = "/api/v1/guardian/audit"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(route).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        guardian = app.state.core.guardian
        with pytest.raises(PermissionError):
            guardian.require("fixture.denied")
        guardian.require("health.read")
        matching = client.get(route, params={"decision": "deny", "action": "fixture.denied", "limit": 1})
        assert matching.status_code == 200
        assert [(item["action"], item["decision"]) for item in matching.json()] == [("fixture.denied", "deny")]
        assert client.get(route, params={"decision": "unknown"}).status_code == 422
        assert client.get(route, params={"action": "fixture.missing"}).json() == []


def test_guardian_audit_cursor_excludes_newer_entries(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    route = "/api/v1/guardian/audit"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        guardian = app.state.core.guardian
        guardian.require("health.read")
        guardian.require("health.read")
        params = {"action": "health.read", "limit": 1}
        newest = client.get(route, params=params).json()[0]
        guardian.require("health.read")
        older = client.get(route, params={**params, "before_id": newest["id"]}).json()
        assert len(older) == 1
        assert older[0]["id"] < newest["id"]
        assert older[0]["action"] == "health.read"
        assert client.get(route, params={"before_id": 0}).status_code == 422



def test_guardian_stop_reports_unconfirmed_persistence(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        guardian = app.state.core.guardian

        def fail_directory_sync():
            raise OSError("test directory sync failure")

        def fail_sqlite_persistence(*_args):
            raise sqlite3.OperationalError("test SQLite failure")

        monkeypatch.setattr(guardian, "_sync_stop_directory", fail_directory_sync)
        monkeypatch.setattr(guardian, "_persist_state", fail_sqlite_persistence)
        result = client.post("/api/v1/guardian/stop")
        assert result.status_code == 503
        assert result.json()["detail"] == {"code": "stop_persistence_unconfirmed", "stopped": True}
        assert guardian.status()["stopped"] is True
        with pytest.raises(PermissionError):
            guardian.require("resources.read")
