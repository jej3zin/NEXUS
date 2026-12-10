import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from nexus import agent_planning, model_router_api, model_router_execution, model_router_runtime, project_planning
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.main import app
from nexus.language_policy import USER_LANGUAGE_GUIDANCE
from nexus.model_compatible import CompatibleProvider
from nexus.model_router import ModelCatalog
from test_projects import setup, task, ACTIONS


def provider(tmp_path, provider_id="llamacpp"):
    path = tmp_path / ("model-" + provider_id + "-identities.json")
    path.write_text(json.dumps({"port": 8080, "models": {"local": "a"*64}}))
    path.chmod(0o600)
    return CompatibleProvider(tmp_path, provider_id)


def profile():
    return dict(name="local", digest="a"*64, tasks=["chat","planning"], context_tokens=4096,
                quantization="Q4", device="cpu", ram_mib=512, vram_mib=0, quality=4, latency=3)


def mock_budget(monkeypatch):
    for module in (model_router_api, model_router_runtime, model_router_execution):
        monkeypatch.setattr(module, "snapshot", lambda root: {"ram": {"available": 4096*1024**2}})
        monkeypatch.setattr(module, "gpu_snapshot", lambda: [])


def completion(message, reason="stop"):
    return {"model": "local", "choices": [{"finish_reason": reason, "message": message}]}


def test_compatible_chat_with_history(tmp_path, monkeypatch):
    from nexus import resources
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    mock_budget(monkeypatch)
    adapter = provider(tmp_path)
    calls = []
    async def request(method, endpoint, payload=None):
        if endpoint == "/v1/models":
            return {"data": [{"id": "local"}]}
        calls.append(payload)
        assert endpoint == "/v1/chat/completions" and "tools" not in payload
        return completion({"content": "Local answer"})
    monkeypatch.setattr(adapter, "_request", request)
    original = model_router_api.local_provider
    monkeypatch.setattr(model_router_api, "local_provider",
                        lambda request, name, inference=False: adapter if name == "llamacpp" else original(request, name, inference))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers["Authorization"] = "Bearer " + app.state.token
        g = app.state.core.guardian
        app.state.model_catalogs["llamacpp"].save(g, profile(), [{"name":"local","digest":"a"*64}], 0, True)
        body = {"model": "local", "message": "next", "history": [{"user":"old","assistant":"answer"}],
                "style": "concise", "routing": {"provider":"llamacpp","digest":"a"*64,
                "context_tokens":4096,"task":"chat","preference":"balanced"}}
        response = c.post("/api/v1/chat", json=body)
        assert response.status_code == 200, response.text
        assert json.loads(response.text)["content"] == "Local answer"
        assert calls[0]["messages"][0]["role"] == "system"
        assert USER_LANGUAGE_GUIDANCE in calls[0]["messages"][0]["content"]
        assert "Current local system date and time:" in calls[0]["messages"][0]["content"]
        assert calls[0]["messages"][-3:] == [{"role":"user","content":"old"},
               {"role":"assistant","content":"answer"},{"role":"user","content":"next"}]
        # A reviewed route can answer facts without loading the model, but
        # must not claim neural generation or effective context.
        fact_body = dict(body, message="Você tem voz? Você tem memória?")
        response = c.post("/api/v1/chat", json=fact_body)
        assert response.status_code == 200, response.text
        frame = json.loads(response.text)
        assert frame["done"] is True
        assert "sem inferência do modelo selecionado" in frame["content"]
        assert "síntese de voz local" in frame["content"]
        assert "memória local" in frame["content"]
        assert "effective_context" not in frame
        assert len(calls) == 1
        # Explicit memory retrieval must still reach the chosen provider.
        response = c.post("/api/v1/chat", json=dict(fact_body, memory_query="reference"))
        assert response.status_code == 200, response.text
        assert json.loads(response.text)["content"] == "Local answer"
        prompt = calls[-1]["messages"][0]["content"]
        assert "Verified operational reference facts" in prompt
        assert "síntese de voz local" in prompt
        assert "memória local" in prompt
        assert "not completed actions" in prompt
        assert len(calls) == 2
        body["routing"]["digest"] = "b"*64
        assert c.post("/api/v1/chat", json=body).status_code == 409
        assert c.post("/api/v1/chat", json=dict(body, message="Você tem voz?")).status_code == 409
        assert len(calls) == 2


@pytest.mark.parametrize("provider_id", ["llamacpp", "localai"])
@pytest.mark.parametrize("invalid",[False,True])
def test_compatible_agent_tool_roundtrip(tmp_path, monkeypatch, invalid, provider_id):
    import sqlite3
    mock_budget(monkeypatch)
    monkeypatch.setattr(agent_planning,"snapshot",lambda _: {"ram":{"available":4096*1024**2}})
    path = tmp_path / "tasks.db"
    sqlite3.connect(path).close()
    g = RuntimeGuardian(path, Policy(allowed=frozenset({"agents.run","models.read","models.configure",
        "resources.read","chat.generate","memory.read"})))
    tasks = AgentTasks(path)
    catalog = ModelCatalog(path,provider_id)
    catalog.save(g, profile(), [{"name":"local","digest":"a"*64}],0,True)
    adapter = provider(tmp_path, provider_id)
    calls = []
    async def request(method, endpoint, payload=None):
        if endpoint == "/v1/models":
            return {"data":[{"id":"local"}]}
        calls.append(payload)
        system = payload["messages"][0]["content"]
        assert system.startswith(USER_LANGUAGE_GUIDANCE + " ")
        assert "Plan the assigned goal" in system
        assert "offline constraints" in system
        assert "never claim that a plan fetched data or authorized network access" in system
        assert json.loads(payload["messages"][1]["content"])["goal"] == "Consultar memória e propor testes locais"
        if len(calls) == 1:
            return completion({"tool_calls":[{"id":"call_1","type":"function","function":{
                "name":"not_offered" if invalid else "memory_search","arguments":json.dumps({"query":"goal"})}}]}, "tool_calls")
        assert payload["messages"][-1]["tool_call_id"] == "call_1"
        assert payload["messages"][-2]["tool_calls"][0]["id"] == "call_1"
        return completion({"content":"Reviewed plan"})
    monkeypatch.setattr(adapter,"_request",request)
    class Memory:
        def search(self, query, limit):
            return []
    item = tasks.submit("planner","Consultar memória e propor testes locais")
    if invalid:
        with pytest.raises(ValueError):
            asyncio.run(agent_planning.execute(tasks,Memory(),g,item["id"],None,
                        catalog=catalog,root=tmp_path,provider=adapter))
        assert tasks.get(item["id"])["state"] == "failed"
        assert len(calls) == 1
    else:
        result = asyncio.run(agent_planning.execute(tasks,Memory(),g,item["id"],None,
                            catalog=catalog,root=tmp_path,provider=adapter))
        assert result["state"] == "completed" and result["result"] == "Reviewed plan"
        assert len(calls) == 2


def test_compatible_project_preview(setup, monkeypatch):
    store, _, skills = setup
    g = RuntimeGuardian(store.path, Policy(allowed=frozenset(ACTIONS | {
        "models.read","models.configure","resources.read","chat.generate"})))
    catalog = ModelCatalog(store.path,"localai")
    catalog.save(g,profile(),[{"name":"local","digest":"a"*64}],0,True)
    mock_budget(monkeypatch)
    monkeypatch.setattr(project_planning,"admit",lambda root:None)
    adapter = provider(store.path.parent,"localai")
    candidate = {"tasks":[task("review")],"plan":{"milestones":["review"],"max_attempts":1}}
    async def request(method, endpoint, payload=None):
        if endpoint == "/v1/models":
            return {"data":[{"id":"local"}]}
        assert payload["response_format"] == {"type":"json_object"}
        assert "tools" not in payload
        return completion({"content":json.dumps(candidate)})
    monkeypatch.setattr(adapter,"_request",request)
    result = asyncio.run(project_planning.preview(g,skills,store.path,"Review",None,
                         model_catalog=catalog,provider=adapter))
    assert result["tasks"] == candidate["tasks"]
    assert store.list(g) == []


@pytest.mark.parametrize("provider_id", ["llamacpp", "localai"])
@pytest.mark.parametrize("mode", ["repair", "invalid_twice", "revoked", "changed_digest", "wrong_model"])
def test_compatible_preview_bounded_repair(setup, monkeypatch, provider_id, mode):
    store, _, skills = setup
    g = RuntimeGuardian(store.path, Policy(allowed=frozenset(ACTIONS | {
        "models.read","models.configure","resources.read","chat.generate"})))
    catalog = ModelCatalog(store.path, provider_id)
    catalog.save(g, profile(), [{"name":"local","digest":"a"*64}], 0, True)
    mock_budget(monkeypatch)
    monkeypatch.setattr(project_planning, "admit", lambda root: None)
    adapter = provider(store.path.parent, provider_id)
    valid = {"tasks":[task("review")],"plan":{"milestones":["review"],"max_attempts":1}}
    invalid = {"tasks":[{**task("review"),"kind":"invented-private-marker"}],"plan":{}}
    calls = []
    async def request(method, endpoint, payload=None):
        if endpoint == "/v1/models":
            return {"data":[{"id":"local","digest":"b"*64 if calls and mode=="changed_digest" else "a"*64}]}
        assert endpoint == "/v1/chat/completions"
        assert payload["response_format"] == {"type":"json_object"}
        assert "tools" not in payload and payload["model"]=="local"
        calls.append(payload)
        assert "invented-private-marker" not in json.dumps(payload)
        if len(calls)==1:
            if mode=="revoked":
                old=g.policy
                g.policy=Policy(old.allowed-{"chat.generate"},old.approval_required)
            response=completion({"content":json.dumps(invalid)})
            if mode=="wrong_model":
                response["model"]="different"
            return response
        assert "previous preview was invalid" in payload["messages"][-1]["content"]
        return completion({"content":json.dumps(invalid if mode=="invalid_twice" else valid)})
    monkeypatch.setattr(adapter,"_request",request)
    def run():
        return asyncio.run(project_planning.preview(g,skills,store.path,"Review",None,
                           model_catalog=catalog,provider=adapter))
    if mode=="repair":
        assert run()["tasks"]==valid["tasks"]
    else:
        with pytest.raises(PermissionError if mode=="revoked" else ValueError):
            run()
    assert len(calls)==(2 if mode in {"repair","invalid_twice"} else 1)
    assert store.list(g)==[]
    assert not project_planning.generation.locked()
