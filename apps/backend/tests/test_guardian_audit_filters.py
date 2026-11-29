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
