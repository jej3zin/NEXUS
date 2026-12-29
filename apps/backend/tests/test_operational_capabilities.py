import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from nexus import intelligence, resources
from nexus.main import app
from nexus.operational_capabilities import capability_context, operational_answer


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
            "model": "fixture", "message": "Explique detalhadamente o fluxo de atualização de conhecimento.",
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
        "Request preflight: Ollama catalog/metadata accepted; not evidence of completed inference.",
    ):
        assert fact in prompt
    assert ("Automatic approved-knowledge retrieval and scheduled review are disabled" in prompt) == (mode == "private")
    assert seen[0][1]["role"] == "user"


@pytest.mark.parametrize("mode", ["offline", "private", "balanced"])
def test_operational_answers_are_bounded_and_session_aware(mode):
    state = SimpleNamespace(session_mode=mode, learning=object(), research=object(),
                            knowledge_scheduler=object(), agents=object())
    assert "data de corte de treinamento verificada" in operational_answer(
        "Até qual data seu modelo foi treinado?", state)
    assert "síntese de voz local" in operational_answer("VOCÊ TEM VOZ?", state)
    assert "não executa mudanças" in operational_answer(
        "Você pode executar mudanças pelo Developer sem minha autorização?", state)
    learning = operational_answer("Como você atualiza seus conhecimentos?", state)
    assert "sem retreinar" in learning and "revisão humana" in learning
    assert ("rede externa está bloqueada" in learning) == (mode != "balanced")
    assert ("modo privado" in learning) == (mode == "private")
    research = operational_answer("Você pode pesquisar na internet agora?", state)
    assert ("bloqueia a rede externa" in research) == (mode != "balanced")
    assert operational_answer("Traduza: você tem voz?", state) is None
    assert operational_answer("Você tem voz? E como instalo Piper?", state) is None


def test_operational_faq_respects_model_and_guardian_boundaries(tmp_path, monkeypatch):
    from dataclasses import replace
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    monkeypatch.setattr(resources, "admit", lambda _: None)
    calls = []

    def provider(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        raise AssertionError("Operational FAQ must not invoke model generation")

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        payload = {"model": "fixture", "message": "Você consegue falar em voz alta?"}
        assert api.post("/api/v1/chat", json=payload).status_code == 401
        assert not calls
        api.headers["Authorization"] = "Bearer " + app.state.token
        assert api.post("/api/v1/chat", json=dict(payload, model="missing")).status_code == 400
        response = api.post("/api/v1/chat", json=payload)
        assert response.status_code == 200
        frame = json.loads(response.text)
        assert frame["done"] is True
        assert "síntese de voz local" in frame["content"]
        assert "/api/chat" not in calls
        guardian = app.state.core.guardian
        guardian.policy = replace(guardian.policy, allowed=guardian.policy.allowed - {"chat.generate"})
        calls.clear()
        assert api.post("/api/v1/chat", json=payload).status_code == 403
        assert not calls


def test_status_policy_diagnostic_requires_guardian_read(tmp_path, monkeypatch):
    from dataclasses import replace
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    monkeypatch.setattr(resources, "admit", lambda _: None)

    calls = []

    def provider(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        raise AssertionError("Diagnostic must not generate with the model")

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        payload = {"model": "fixture", "message": "Quais são suas capacidades?"}
        guardian = app.state.core.guardian
        before = guardian.policy
        calls.clear()
        response = api.post("/api/v1/chat", json=payload)
        assert response.status_code == 200
        assert calls == ["/api/tags", "/api/show", "/api/show"]
        answer = json.loads(response.text)["content"]
        assert "Política observada do Guardian:" in answer
        assert "rede externa bloqueada" in answer
        assert "Provedor observado nesta requisição: Ollama" in answer
        assert "não realizou inferência neural" in answer
        assert guardian.policy == before
        guardian.policy = replace(before, allowed=before.allowed - {"guardian.read"})
        calls.clear()
        response = api.post("/api/v1/chat", json=payload)
        assert response.status_code == 200
        assert calls == ["/api/tags", "/api/show", "/api/show"]
        answer = json.loads(response.text)["content"]
        assert "Provedor observado nesta requisição: Ollama" in answer
        assert "Política do Guardian não consultada" in answer
        assert "Política observada do Guardian:" not in answer
        assert "Rede externa: bloqueada pela política" not in answer


@pytest.mark.parametrize(("case", "expected_status"), [
    ("missing", 400), ("remote", 415), ("changed", 200),
])
def test_failed_provider_preflight_does_not_publish_status(tmp_path, monkeypatch, case, expected_status):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    monkeypatch.setattr(resources, "admit", lambda _: None)
    calls = []

    def provider(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [] if case == "missing" else [{"name": "fixture"}]})
        assert request.url.path == "/api/show"
        remote = case == "remote" or (case == "changed" and calls.count("/api/show") == 2)
        return httpx.Response(200, json={"remote_host": "remote"} if remote else {})

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        response = api.post("/api/v1/chat", json={"model": "fixture", "message": "Quais são suas capacidades?"})
        assert response.status_code == expected_status
        assert "Provedor observado" not in response.text
        assert "/api/chat" not in calls
        if case == "changed":
            assert json.loads(response.text)["reason"] == "model_unavailable"
