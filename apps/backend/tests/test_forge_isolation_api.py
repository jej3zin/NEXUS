from fastapi.testclient import TestClient

from nexus.main import app


def test_forge_diagnostic_is_local_and_guardian_protected(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    probes = []
    diagnostic = {"available": True, "reason": "verified", "checks": {"network_namespace": True}}
    monkeypatch.setattr("nexus.local_update_api.isolation_diagnostics", lambda: probes.append(True) or diagnostic)
    endpoint = "/api/v1/local-update/isolation-probe"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(endpoint).status_code == 401
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        assert client.get(endpoint).json() == {**diagnostic, "scope": "fixed_bubblewrap_probe"}
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.get(endpoint).status_code == 403
        assert probes == [True]
