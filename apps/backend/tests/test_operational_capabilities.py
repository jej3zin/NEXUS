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


def test_status_monitor_is_scoped_and_never_enters_model_prompt(tmp_path, monkeypatch):
    from dataclasses import replace
    import sqlite3

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    monkeypatch.setattr(resources, "admit", lambda _: None)
    calls, observations, prompts = [], [], []

    def provider(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        prompts.append(json.loads(request.content)["messages"][0]["content"])
        return httpx.Response(200, content=b'{"message":{"content":"ok"},"done":true}\n')

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        monitor = app.state.operational_monitor
        guardian = app.state.core.guardian
        original = guardian.policy
        state = ["fresh"]

        def observation():
            observations.append(True)
            return state[0]

        def forbidden(*args):
            raise AssertionError("No monitor report or collection in chat")

        monkeypatch.setattr(monitor, "awareness_state", observation)
        monkeypatch.setattr(monitor, "report", forbidden)
        payload = {"model": "fixture", "message": "Quais são suas capacidades?"}

        def ask():
            calls.clear()
            result = api.post("/api/v1/chat", json=payload)
            assert result.status_code == 200, result.text
            assert calls == ["/api/tags", "/api/show", "/api/show"]
            return json.loads(result.text)["content"]

        assert "há amostra recente" in ask()
        state[0] = "stale"
        assert "última amostra está desatualizada" in ask()
        assert len(observations) == 2
        for action in ("resources.read", "linux.diagnostics.read"):
            guardian.policy = replace(original, allowed=original.allowed - {action})
            assert "Monitor operacional não consultado" in ask()
            assert len(observations) == 2
        guardian.policy = replace(original,
                                  approval_required=original.approval_required | {"resources.read"})
        assert "Monitor operacional não consultado" in ask()
        assert len(observations) == 2
        guardian.policy = original
        app.state.session_mode = "private"
        assert "Monitor operacional não consultado no modo privado" in ask()
        assert len(observations) == 2
        app.state.session_mode = "offline"
        state[0] = "PRIVATE-MONITOR-DATA"
        answer = ask()
        assert "estado não confirmado" in answer and "PRIVATE-MONITOR-DATA" not in answer
        assert len(observations) == 3

        def revoked():
            guardian.policy = replace(original, allowed=original.allowed - {"linux.diagnostics.read"})
            return "fresh"

        monkeypatch.setattr(monitor, "awareness_state", revoked)
        answer = ask()
        assert "Monitor operacional não consultado" in answer and "há amostra recente" not in answer
        guardian.policy = original
        original_require = guardian.require

        def audit_unavailable(action, *args, **kwargs):
            if action == "linux.diagnostics.read":
                raise sqlite3.OperationalError("fixture audit unavailable")
            return original_require(action, *args, **kwargs)

        with monkeypatch.context() as scoped:
            scoped.setattr(guardian, "require", audit_unavailable)
            scoped.setattr(monitor, "awareness_state", forbidden)
            assert "Monitor operacional não consultado" in ask()
        with monkeypatch.context() as scoped:
            scoped.setattr(monitor, "awareness_state", None)
            assert "estado não confirmado" in ask()
        monkeypatch.setattr(monitor, "awareness_state", forbidden)
        result = api.post("/api/v1/chat", json=dict(payload, message="Explique um conceito genérico."))
        assert result.status_code == 200, result.text
        assert prompts and "Monitor operacional" not in prompts[-1]
        assert "PRIVATE-MONITOR-DATA" not in prompts[-1]


def test_developer_status_is_scoped_and_never_confirms_execution(tmp_path, monkeypatch):
    from dataclasses import replace
    import sqlite3

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    monkeypatch.setattr(resources, "admit", lambda _: None)
    calls, observations, prompts = [], [], []

    def provider(request):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "fixture"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        prompts.append(json.loads(request.content)["messages"][0]["content"])
        return httpx.Response(200, content=b'{"message":{"content":"ok"},"done":true}\n')

    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(provider)))
    with TestClient(app, base_url="http://127.0.0.1") as api:
        api.headers["Authorization"] = "Bearer " + app.state.token
        worker = app.state.developer_startup
        guardian = app.state.core.guardian
        original = guardian.policy
        state = ["passed"]

        def observe(epoch):
            assert epoch == guardian.epoch
            observations.append(True)
            return state[0]

        def forbidden(*args, **kwargs):
            raise AssertionError("Chat cannot invoke startup/Developer operations")

        monkeypatch.setattr(worker, "awareness_state", observe)
        monkeypatch.setattr(worker, "report", forbidden)
        monkeypatch.setattr(worker, "run", forbidden)
        payload = {"model": "fixture", "message": "O Local CI está disponível?"}

        def ask(message=None):
            calls.clear()
            req = dict(payload, message=message) if message is not None else payload
            response = api.post("/api/v1/chat", json=req)
            assert response.status_code == 200, response.text
            assert calls == ["/api/tags", "/api/show", "/api/show"]
            return json.loads(response.text)["content"]

        answer = ask()
        assert "último diagnóstico de integridade recente aprovado" in answer
        assert "prontidão do Local CI não foi confirmada" in answer
        assert "não autoriza nem executa mudanças" in answer
        assert "Monitor operacional:" not in answer
        assert observations == [True]
        state[0] = "stale"
        assert "evidência anterior não atual" in ask("Quais são suas capacidades?")
        assert len(observations) == 2
        for action in ("guardian.read", "developer.read"):
            guardian.policy = replace(original, allowed=original.allowed - {action})
            assert "Developer / Local CI não consultado" in ask()
            assert len(observations) == 2
        guardian.policy = replace(original, approval_required=original.approval_required | {"developer.read"})
        assert "Developer / Local CI não consultado" in ask()
        assert len(observations) == 2
        guardian.policy = original
        app.state.session_mode = "private"
        assert "Developer / Local CI não consultado no modo privado" in ask()
        assert len(observations) == 2
        app.state.session_mode = "offline"
        state[0] = "PRIVATE-STARTUP"
        answer = ask()
        assert "estado do diagnóstico não confirmado" in answer and "PRIVATE-STARTUP" not in answer
        assert len(observations) == 3

        def revoke(epoch):
            guardian.policy = replace(original, allowed=original.allowed - {"developer.read"})
            return "passed"

        monkeypatch.setattr(worker, "awareness_state", revoke)
        answer = ask()
        assert "Developer / Local CI não consultado" in answer
        assert "diagnóstico de integridade recente aprovado" not in answer
        guardian.policy = original
        original_require = guardian.require

        def audit_unavailable(action, *args, **kwargs):
            if action == "developer.read":
                raise sqlite3.OperationalError("fixture audit unavailable")
            return original_require(action, *args, **kwargs)

        with monkeypatch.context() as scoped:
            scoped.setattr(guardian, "require", audit_unavailable)
            scoped.setattr(worker, "awareness_state", forbidden)
            assert "Developer / Local CI não consultado" in ask()
        with monkeypatch.context() as scoped:
            scoped.setattr(worker, "awareness_state", None)
            assert "estado do diagnóstico não confirmado" in ask()
        monkeypatch.setattr(worker, "awareness_state", forbidden)
        assert "não executa mudanças" in ask("O que o agente Developer pode fazer?")
        response = api.post("/api/v1/chat", json=dict(payload, message="Explique um conceito genérico."))
        assert response.status_code == 200, response.text
        assert prompts and "Developer / Local CI:" not in prompts[-1]
        assert "PRIVATE-STARTUP" not in prompts[-1]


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
