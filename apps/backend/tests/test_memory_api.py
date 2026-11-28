from fastapi.testclient import TestClient
from nexus.main import app

def test_memory_api(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/v1/memories/export").status_code == 401
        c.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        base = "/api/v1/memories"
        response = c.post(base, json={"content":"Memória local NEXUS"})
        assert response.status_code == 201
        item = response.json()
        assert c.get(base+"/search", params={"q":"memoria NEXUS","terms":True}).json() == [item]
        assert c.get(base+"/export").json() == [item]
        assert c.get(base+"/markdown").json()[0]["filename"] == item["id"]+".md"
        assert c.delete(base+"/"+item["id"]).json() == {"deleted":True}
        assert c.get(base+"/export").json() == []
        assert c.delete(base+"/"+item["id"]).status_code == 404
