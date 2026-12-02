from fastapi.testclient import TestClient

from nexus.main import app


def test_switch_profiles_isolates_memory_token_and_guardian(tmp_path, monkeypatch):
    for index, (name, mode) in enumerate((("first", "balanced"), ("second", "offline"), ("first", "balanced"))):
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / name))
        monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            client.headers["Authorization"] = "Bearer " + app.state.token
            if name == "second":
                assert client.get("/health", headers={"Authorization": old}).status_code == 401
                assert not client.get("/api/v1/guardian/status").json()["stopped"]
                assert app.state.memory.search("orchid") == []
                policy = client.get("/api/v1/guardian/policy").json()
                assert policy["default"] == "deny"
                assert all(row["action"] != "network.external" for row in policy["actions"])
            elif index == 2:
                assert app.state.core.guardian.status()["stopped"]
                assert client.headers["Authorization"] == old
                assert app.state.memory.search("orchid")
            else:
                old = client.headers["Authorization"]
                assert client.post("/api/v1/memories", json={"content": "orchid"}).status_code == 201
                assert client.post("/api/v1/guardian/stop").status_code == 200
