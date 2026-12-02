import json
import pytest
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


@pytest.mark.parametrize("mode", ["wrong_model", "tools", "oversized", "changed_digest", "memory_revoked"])
def test_routed_stream_rejects_untrusted_provider_output(tmp_path, monkeypatch, mode):
    from dataclasses import replace
    from nexus import model_router_api, resources
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(resources, "admit", lambda _: None)
    digest = "a" * 64
    previews = []
    async def preview(body, request):
        previews.append(body)
        ident = "b" * 64 if mode == "changed_digest" and len(previews) >= 3 else digest
        return {"selected": {"identity": "local:latest@" + ident}}
    monkeypatch.setattr(model_router_api, "preview", preview)
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local:latest"}]})
        item = {"model":"local:latest", "message":{"content":"untrusted final"}, "done":True}
        if mode == "wrong_model":
            item["model"] = "different"
        elif mode == "tools":
            item["message"]["tool_calls"] = [{"function":{"name":"memory_search"}}]
        elif mode == "oversized":
            item["message"]["content"] = "x" * (intelligence.MAX_LINE_BYTES + 1)
        elif mode == "memory_revoked":
            g = app.state.core.guardian
            g.policy = replace(g.policy, allowed=g.policy.allowed - {"memory.read"})
        return httpx.Response(200, content=(json.dumps(item) + "\n").encode())
    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url=intelligence.OLLAMA, transport=httpx.MockTransport(handler)))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers["Authorization"] = "Bearer " + app.state.token
        body = {"model":"local:latest", "message":"hello", "routing":{
            "digest":digest, "context_tokens":4096, "task":"chat", "preference":"balanced"}}
        if mode == "memory_revoked":
            body["memory_query"] = "local"
        response = c.post("/api/v1/chat", json=body)
        assert response.status_code == 200
        chunks = [json.loads(line) for line in response.text.splitlines()]
        assert chunks[-1]["done"] is True and chunks[-1]["error"]
        assert not any("content" in chunk for chunk in chunks)
        if mode == "changed_digest":
            assert len(previews) == 3
