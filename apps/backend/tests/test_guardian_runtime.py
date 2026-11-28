import pytest
from nexus.guardian import RuntimeGuardian, Policy

def test_stop_persists(tmp_path):
    path = tmp_path / "guardian.db"
    policy = Policy(frozenset({"guardian.stop","guardian.resume","health.read","chat.generate"}))
    guardian = RuntimeGuardian(path, policy)
    guardian.require("chat.generate")
    guardian.set_stopped(True)
    reopened = RuntimeGuardian(path, policy)
    assert reopened.status() == {"stopped": True}
    with pytest.raises(PermissionError):
        reopened.require("chat.generate")
    reopened.require("health.read")
    reopened.set_stopped(False)
    reopened.require("chat.generate")
    assert any(row["decision"] == "deny" for row in reopened.audit())

def test_guardian_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        base = "/api/v1/guardian"
        assert c.post(base+"/stop").status_code == 401
        c.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        assert c.post(base+"/stop").json() == {"stopped":True}
        assert c.get("/api/v1/models").status_code == 403
        assert c.get("/health").status_code == 200
        assert c.get(base+"/audit").status_code == 200
        assert c.post(base+"/resume").json() == {"stopped":False}
