import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from nexus import intelligence, resources
from nexus.main import app
from nexus.operational_capabilities import capability_context


def test_missing_subsystems_do_not_claim_availability():
    text = capability_context(SimpleNamespace())
    assert "learning subsystem availability is not established" in text
    assert "research subsystem availability is not established" in text
    assert "actual voice availability is not known" in text
    assert "Never invent a training cutoff" in text


@pytest.mark.parametrize("mode", ["offline", "private"])
def test_initialized_capabilities_in_chat_prompt(tmp_path, monkeypatch, mode):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    monkeypatch.setattr(resources, "admit", lambda _: None)
    seen = []

    def provider(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        seen.append(json.loads(request.content)["messages"])
        return httpx.Response(200, content=b'{"message":{"content":"ok"},"done":true}\n')

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        response = api.post("/api/v1/chat", json={
            "model": "fixture", "message": "Como você atualiza seus conhecimentos?",
            "history": [{"user": "Você tem voz?", "assistant": "Não tenho voz."}],
        })
        assert response.status_code == 200
        assert json.loads(response.content.splitlines()[-1]) == {"content": "ok", "done": True}
    assert len(seen) == 1
    system = seen[0][0]
    assert system["role"] == "system"
    prompt = system["content"]
    for fact in (
        "human-approved knowledge", "without retraining model weights",
        "Network research is disabled in this session.",
        "does not fetch new information or auto-approve facts",
        "local voice synthesis", "invalid credentials must remain rejected",
        "cannot itself initiate research", "Never invent a training cutoff",
    ):
        assert fact in prompt
    assert ("Automatic approved-knowledge retrieval and scheduled review are disabled" in prompt) == (mode == "private")
    assert seen[0][1]["role"] == "user"
