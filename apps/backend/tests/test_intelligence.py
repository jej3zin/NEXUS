import json
import httpx
from fastapi.testclient import TestClient
from nexus.main import app
from nexus import intelligence

def test_intelligence(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    def handler(request):
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local:latest"}]})
        assert request.url.path == "/api/chat"
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, text='{"message":{"content":"hello"},"done":false}\n{"done":true}\n')
    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url=intelligence.OLLAMA, transport=httpx.MockTransport(handler)))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/v1/models").status_code == 401
        assert c.post("/api/v1/chat", json={"model":"local:latest","message":"hello"}).status_code == 401
        c.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        assert c.get("/api/v1/models").json() == {"models": ["local:latest"]}
        assert c.post("/api/v1/chat", json={"model":"unknown","message":"hello"}).status_code == 400
        response = c.post("/api/v1/chat", json={"model":"local:latest","message":"hello"})
        assert response.status_code == 200
        assert [json.loads(line) for line in response.text.splitlines()] == [
            {"content":"hello","done":False}, {"content":"","done":True}]
