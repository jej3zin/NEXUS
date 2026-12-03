import json
import httpx
import pytest
from fastapi.testclient import TestClient
from nexus.main import app
from nexus import intelligence

@pytest.mark.parametrize(("mode", "expected_options"), [
    ("balanced", {"num_ctx": 2048, "num_predict": 1024}),
    ("economy", {"num_ctx": 2048, "num_predict": 512, "num_thread": 2}),
    ("performance", {"num_ctx": 4096, "num_predict": 1024}),
])
def test_intelligence(tmp_path, monkeypatch, mode, expected_options):
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    def handler(request):
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local:latest"}]})
        assert request.url.path == "/api/chat"
        assert json.loads(request.content)["stream"] is True
        assert json.loads(request.content)["options"] == expected_options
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


def test_routed_chat_contract(tmp_path, monkeypatch):
    from nexus import model_router_api
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    digest = "a" * 64
    calls = []
    effective = [4096]
    async def preview(body, request):
        assert body.context_tokens == 4096
        return {"selected": {"identity": "local:latest@" + digest}}
    monkeypatch.setattr(model_router_api, "preview", preview)
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local:latest"}]})
        calls.append(json.loads(request.content))
        return httpx.Response(200, text=json.dumps({"done": True, "context_length": effective[0]}) + "\n")
    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url=intelligence.OLLAMA, transport=httpx.MockTransport(handler)))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        body = {"model": "local:latest", "message": "hello", "routing": {
            "digest": digest, "context_tokens": 4096, "task": "chat", "preference": "balanced"}}
        response = c.post("/api/v1/chat", json=body)
        assert response.status_code == 200
        assert calls[-1]["options"]["num_ctx"] == 4096
        assert json.loads(response.text)["effective_context"] == 4096
        effective[0] = 2048
        response = c.post("/api/v1/chat", json=body)
        assert json.loads(response.text)["reason"] == "context_mismatch"
        body["routing"]["digest"] = "b" * 64
        assert c.post("/api/v1/chat", json=body).status_code == 409
        assert len(calls) == 2
        body.pop("routing")
        assert c.post("/api/v1/chat", json=body).status_code == 200
        assert calls[-1]["options"]["num_ctx"] == 2048


@pytest.mark.parametrize("change", ["routing", "ram"])
def test_chat_rechecks_admission_before_provider_generation(tmp_path, monkeypatch, change):
    from nexus import model_router_api, resources
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    digest="a"*64
    previews=[]
    admissions=[]
    generations=[]
    async def preview(body, request):
        previews.append(True)
        if change=="routing" and len(previews)>1:
            return {"selected":None}
        return {"selected":{"identity":"local:latest@"+digest}}
    def admit(root):
        admissions.append(True)
        if change=="ram" and len(admissions)>1:
            raise RuntimeError("Insufficient local resources")
    def handler(request):
        if request.url.path=="/api/tags":
            return httpx.Response(200,json={"models":[{"name":"local:latest"}]})
        generations.append(request)
        return httpx.Response(200,text='{"done":true}\n')
    monkeypatch.setattr(model_router_api,"preview",preview)
    monkeypatch.setattr(resources,"admit",admit)
    monkeypatch.setattr(intelligence,"client",lambda:httpx.AsyncClient(base_url=intelligence.OLLAMA,transport=httpx.MockTransport(handler)))
    with TestClient(app,base_url="http://127.0.0.1") as c:
        c.headers["Authorization"]="Bearer "+app.state.token
        body={"model":"local:latest","message":"Private context","routing":{"digest":digest,"context_tokens":4096,"task":"chat","preference":"balanced"}}
        response=c.post("/api/v1/chat",json=body)
        assert response.status_code==200
        assert json.loads(response.text)["reason"]==("routing_changed" if change=="routing" else "resource_unavailable")
        assert generations==[]
        assert not intelligence.generation.locked()
