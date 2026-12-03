import asyncio
import json

from fastapi.testclient import TestClient
import httpx

from nexus import intelligence, resources
from nexus.main import app


def test_guardian_stop_finishes_pending_chat_with_valid_ndjson(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(resources, "admit", lambda _: None)
    cancelled = False

    class PendingStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            nonlocal cancelled
            yield b'{"message":{"content":"partial"},"done":false}\n'
            app.state.core.guardian.set_stopped(True)
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled = True
                raise

    def provider(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        return httpx.Response(200, stream=PendingStream())

    def client():
        return httpx.AsyncClient(
            base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)
        )

    monkeypatch.setattr(intelligence, "client", client)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        response = api.post("/api/v1/chat", json={"model": "fixture", "message": "hello"})
        assert response.status_code == 200
        assert response.content.endswith(b"\n")
        assert [json.loads(line) for line in response.content.splitlines()] == [
            {"content": "partial", "done": False},
            {"error": "Generation stopped", "reason": "guardian_stop", "done": True},
        ]
        assert cancelled
