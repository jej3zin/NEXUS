import asyncio
import sqlite3
from unittest.mock import AsyncMock
import httpx
import pytest
from nexus.agents import AgentTasks
from nexus.guardian import RuntimeGuardian, Policy
from nexus import agent_planning as planning

def test_planning(tmp_path, monkeypatch):
    path = tmp_path / "tasks.db"
    sqlite3.connect(path).close()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"agents.run","models.read","chat.generate","memory.read","guardian.stop"})))
    task = store.submit("planner","Consultar memória e propor testes locais")["id"]
    class Memory:
        def search(self, query, limit):
            return []
    calls = []
    def handler(request):
        import json
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert "do not replace local tests with online tests" in body["messages"][0]["content"]
        assert "in the language of the goal" in body["messages"][0]["content"]
        assert json.loads(body["messages"][1]["content"])["goal"] == "Consultar memória e propor testes locais"
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(200,json={"message":{"tool_calls":[{"function":{"name":"memory_search","arguments":{"query":"objective"}}}]}})
        assert b'"role":"tool"' in request.content
        return httpx.Response(200,json={"message":{"content":"Personalized plan"}})
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024*1024*1024}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"client",lambda: httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    result = asyncio.run(planning.execute(store,Memory(),guardian,task,"local"))
    assert result["state"] == "completed"
    assert result["result"] == "Personalized plan"
    task = store.submit("planner","another")["id"]
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        asyncio.run(planning.execute(store,Memory(),guardian,task,"local"))
    assert store.get(task)["state"] == "queued"


def test_agent_research_plan_cannot_fetch(tmp_path, monkeypatch):
    path = tmp_path / "tasks.db"
    sqlite3.connect(path).close()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"agents.run","models.read","chat.generate","research.read"})))
    args = {"owner":"Example","repo":"Project","commit":"a"*40,"files":["README.md"]}
    task = store.submit("planner","Prepare a research plan for Example/Project README.md at " + args["commit"])["id"]
    calls = []
    def handler(request):
        import json
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 1:
            assert "research_plan" in [t["function"]["name"] for t in body["tools"]]
            return httpx.Response(200,json={"message":{"tool_calls":[{"function":{"name":"research_plan","arguments":args}}]}})
        tool = body["messages"][-1]
        assert tool["tool_name"] == "research_plan"
        assert json.loads(tool["content"])["requires_confirmation"] is True
        return httpx.Response(200,json={"message":{"content":"Proposed plan; awaiting human confirmation"}})
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024*1024*1024}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"client",lambda: httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    result = asyncio.run(planning.execute(store,object(),guardian,task,"local"))
    assert result["state"] == "completed"
    assert len(calls) == 2
    assert all(item["action"] != "network.external" for item in guardian.audit())


@pytest.mark.parametrize("mode", ["batch", "repeat", "excess", "late", "unknown"])
def test_bounded_ollama_tool_requests(tmp_path, monkeypatch, mode):
    import json
    path = tmp_path / "tasks.db"
    sqlite3.connect(path).close()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "agents.run", "models.read", "chat.generate", "memory.read"})))
    task = store.submit("planner", "objective")["id"]
    requests = []
    searches = []

    class Memory:
        def search(self, query, limit):
            searches.append(query)
            return []

    def call(query, name="memory_search"):
        return {"function": {"name": name, "arguments": {"query": query}}}

    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            calls = {
                "batch": [call("one"), call("two"), call("three")],
                "repeat": [call("one")],
                "excess": [call(str(i)) for i in range(4)],
                "late": [call("one"), call("two"), call("three")],
                "unknown": [call("one"), call("two", "system.execute")],
            }[mode]
            return httpx.Response(200, json={"message": {"tool_calls": calls}})
        if mode == "repeat" and len(requests) == 2:
            return httpx.Response(200, json={"message": {"tool_calls": [call("one")]}})
        assert body["tools"] == []
        assert "Tool use is finished" in body["messages"][-1]["content"]
        assert "preserving its local/offline constraints" in body["messages"][-1]["content"]
        if mode == "late":
            return httpx.Response(200, json={"message": {"tool_calls": [call("four")]}})
        return httpx.Response(200, json={"message": {"content": "Short plan"}})

    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    monkeypatch.setattr(planning, "snapshot", lambda _: {"ram": {"available": 1024**3}})
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    if mode in ("excess", "late", "unknown"):
        with pytest.raises(ValueError):
            asyncio.run(planning.execute(store, Memory(), guardian, task, "local"))
        assert store.get(task)["state"] == "failed"
    else:
        result = asyncio.run(planning.execute(store, Memory(), guardian, task, "local"))
        assert result["state"] == "completed"
    assert searches == {
        "batch": ["one", "two", "three"], "repeat": ["one"],
        "excess": [], "late": ["one", "two", "three"], "unknown": [],
    }[mode]
    assert len(requests) == {"batch": 2, "repeat": 3, "excess": 1, "late": 2, "unknown": 1}[mode]


def test_disabling_planner_during_provider_request_discards_result(tmp_path, monkeypatch):
    path = tmp_path / "tasks.db"
    path.touch()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"agents.run", "models.read", "chat.generate"})))
    task = store.submit("planner", "Revisar notas")["id"]
    cancelled = False

    async def handler(request):
        nonlocal cancelled
        store.controls.set("area", "planning", False)
        store.controls.set("area", "planning", True)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled = True
            raise

    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024*1024*1024}})
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)
    ))
    with pytest.raises(PermissionError):
        asyncio.run(planning.execute(store, object(), guardian, task, "local"))
    assert cancelled
    assert store.get(task)["state"] == "interrupted"
    assert store.get(task)["result"] is None


@pytest.mark.parametrize("goal,commit", [
    ("Review local notes", "main"),
    ("Review Example/Project README.md at " + "a"*40, "b"*40),
    ("Review Example/Project at " + "a"*40, "a"*40),
])
def test_agent_rejects_unsupplied_research_scope_and_recovers(tmp_path, monkeypatch, goal, commit):
    import json
    path = tmp_path / "tasks.db"
    path.touch()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "agents.run", "models.read", "chat.generate", "memory.read", "research.read"})))
    task = store.submit("planner", goal)["id"]
    observed = []
    original = planning.dispatch

    def dispatch(name, *args, **kwargs):
        observed.append(name)
        return original(name, *args, **kwargs)

    class Memory:
        def search(self, query, limit):
            return []

    requests = []
    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            offered = {t["function"]["name"] for t in body["tools"]}
            assert ("research_plan" in offered) == ("a"*40 in goal)
            return httpx.Response(200, json={"message":{"tool_calls":[
                {"function":{"name":"research_plan","arguments":{
                    "owner":"Example","repo":"Project","commit":commit,"files":["README.md"]}}},
                {"function":{"name":"memory_search","arguments":{"query":"notes"}}}]}})
        assert "Research request rejected" in body["messages"][-2]["content"]
        return httpx.Response(200, json={"message":{"content":"Local review; no research performed."}})

    monkeypatch.setattr(planning, "dispatch", dispatch)
    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    monkeypatch.setattr(planning, "snapshot", lambda _: {"ram": {"available": 1024**3}})
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    result = asyncio.run(planning.execute(store, Memory(), guardian, task, "local"))
    assert result["state"] == "completed"
    assert observed == ["memory_search"]
    assert len(requests) == 2
    assert all(row["action"] != "network.external" for row in guardian.audit())


def test_research_scope_rejects_partial_paths():
    args = {"owner":"Example","repo":"Project","commit":"a"*40,"files":["README.md"]}
    assert planning.research_scope_matches("https://github.com/Example/Project " + "a"*40 + " README.md", args)
    for scope in ("OtherExample/Project", "Example/Project-other", "Example/Project/sub"):
        assert not planning.research_scope_matches(scope + " " + "a"*40 + " README.md", args)
    assert not planning.research_scope_matches("Example/Project " + "a"*40 + " docs/README.md", args)


@pytest.mark.parametrize("mode", ["model", "incomplete", "oversized"])
def test_agent_rejects_invalid_provider_envelope(tmp_path, monkeypatch, mode):
    path = tmp_path / "tasks.db"
    path.touch()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"agents.run", "models.read", "chat.generate"})))
    item = store.submit("planner", "Review notes")
    def handler(request):
        value = {"model":"different" if mode == "model" else "local",
                 "done": mode != "incomplete",
                 "message":{"content":"x"*1048577 if mode == "oversized" else "plan"}}
        return httpx.Response(200, json=value)
    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    monkeypatch.setattr(planning, "snapshot", lambda _: {"ram": {"available": 1024**3}})
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    with pytest.raises(ValueError):
        asyncio.run(planning.execute(store, object(), guardian, item["id"], "local"))
    assert store.get(item["id"])["state"] == "failed"
    assert store.get(item["id"])["result"] is None


def test_specialist_consultation_respects_profile_and_context(tmp_path, monkeypatch):
    import json
    path=tmp_path/"tasks.db"
    path.touch()
    store=AgentTasks(path)
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"agents.run","models.read","chat.generate"})))
    observed=store.controls.profile("reviewer")
    store.controls.configure("reviewer",dict(observed["profile"],tools=[],max_tool_calls=0,context_tokens=2048,output_tokens=128),observed["revision"])
    task=store.submit("reviewer","What should I review?")["id"]
    def handler(request):
        body=json.loads(request.content)
        assert "NEXUS" in body["messages"][0]["content"]
        assert body["messages"][1]["content"]=="Previous question"
        assert body["messages"][2]["content"]=="Previous answer"
        assert body["tools"]==[]
        assert body["options"]["num_predict"]==128
        assert body["options"]["num_ctx"]==2048
        return httpx.Response(200,json={"message":{"content":"Review the evidence."}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024*1024*1024}})
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    result=asyncio.run(planning.execute(store,object(),guardian,task,"local",conversation=True,history=[{"user":"Previous question","assistant":"Previous answer"}]))
    assert result["state"]=="completed" and result["result"]=="Review the evidence."
    remote=store.submit("reviewer","Another question")["id"]
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=False))
    with pytest.raises(PermissionError):
        asyncio.run(planning.execute(store,object(),guardian,remote,"local",conversation=True))
    assert store.get(remote)["result"] is None
