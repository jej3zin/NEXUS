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
    task = store.submit("planner","objective")["id"]
    class Memory:
        def search(self, query, limit):
            return []
    calls = []
    def handler(request):
        assert request.url.path == "/api/chat"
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
        system=body["messages"][0]["content"]
        assert "NEXUS" in system
        assert "session mode=offline" in system
        assert "External network research is blocked" in system
        assert "Only tools offered by this specialist profile" in system
        assert "private-token" not in system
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
    from types import SimpleNamespace
    state=SimpleNamespace(session_mode="offline",memory=object(),token="private-token")
    result=asyncio.run(planning.execute(store,object(),guardian,task,"local",conversation=True,history=[{"user":"Previous question","assistant":"Previous answer"}],awareness_state=state))
    assert result["state"]=="completed" and result["result"]=="Review the evidence."
    remote=store.submit("reviewer","Another question")["id"]
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=False))
    with pytest.raises(PermissionError):
        asyncio.run(planning.execute(store,object(),guardian,remote,"local",conversation=True))
    assert store.get(remote)["result"] is None


@pytest.mark.parametrize("mode", ["batch", "duplicate", "over_budget", "invalid_second", "invalid_arguments", "wrong_model", "incomplete", "oversized", "thinking_only", "truncated_tools"])
def test_agent_tool_budget_and_response_bounds(tmp_path, monkeypatch, mode):
    import json
    path=tmp_path/"tasks.db"
    path.touch()
    store=AgentTasks(path)
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"agents.run","models.read","chat.generate","memory.read"})))
    observed=store.controls.profile("planner")
    store.controls.configure("planner",dict(observed["profile"],max_tool_calls=2),observed["revision"])
    task=store.submit("planner","Review local memory")["id"]
    requests=[]
    dispatched=[]
    def call(query):
        return {"function":{"name":"memory_search","arguments":{"query":query}}}
    def handler(request):
        body=json.loads(request.content)
        requests.append(body)
        assert body["think"] is False
        assert body["keep_alive"]==(30 if body["tools"] else 0)
        assert request.extensions["timeout"]["read"]==120
        if len(requests)>1:
            assert body["tools"]==[]
            return httpx.Response(200,json={"message":{"content":"Finished"}})
        calls=[call("first"),call("second")]
        if mode=="duplicate":
            calls=[call("first"),call("first")]
        elif mode=="over_budget":
            calls.append(call("third"))
        elif mode=="invalid_second":
            calls[1]={"function":{"name":"forbidden","arguments":{}}}
        elif mode=="invalid_arguments":
            calls[1]=call(" ")
        elif mode=="wrong_model":
            return httpx.Response(200,json={"model":"other","message":{"content":"Invalid"}})
        elif mode=="incomplete":
            return httpx.Response(200,json={"done":False,"message":{"content":"Invalid"}})
        elif mode=="thinking_only":
            return httpx.Response(200,json={"done":True,"done_reason":"length","message":{"thinking":"private reasoning","content":""}})
        elif mode=="truncated_tools":
            return httpx.Response(200,json={"done":True,"done_reason":"length","message":{"tool_calls":calls}})
        elif mode=="oversized":
            return httpx.Response(200,content=b"x"*1_048_577)
        return httpx.Response(200,json={"message":{"tool_calls":calls}})
    def dispatch(name,args,*rest):
        dispatched.append(args["query"])
        return []
    monkeypatch.setattr(planning,"dispatch",dispatch)
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024*1024*1024}})
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    if mode in {"batch","duplicate"}:
        result=asyncio.run(planning.execute(store,object(),guardian,task,"local"))
        assert result["state"]=="completed"
        assert dispatched==(["first","second"] if mode=="batch" else ["first"])
        assert len(requests)==2
    else:
        with pytest.raises((ValueError,PermissionError)):
            asyncio.run(planning.execute(store,object(),guardian,task,"local"))
        assert dispatched==[]
        assert store.get(task)["state"]=="failed"
    assert not planning.generation.locked()


@pytest.mark.parametrize("mode", ["invented_repo", "invented_commit", "invented_file", "no_revision", "missing_skill", "changed_skill", "wrong_version"])
def test_agent_rejects_invented_or_unavailable_references(tmp_path, monkeypatch, mode):
    import json
    path=tmp_path/"tasks.db"
    path.touch()
    store=AgentTasks(path)
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"agents.run","models.read","chat.generate","research.read","skills.read","skills.run"})))
    goal="Review Example/Project README.md at " + "a"*40
    args={"owner":"Example","repo":"Project","commit":"a"*40,"files":["README.md"]}
    name="research_plan"
    class Skills:
        catalog=[{"slug":"normalize","version":1}]
        def discover(self,g):
            return list(self.catalog)
    skills=Skills()
    if mode=="invented_repo":
        args["repo"]="Other"
    elif mode=="invented_commit":
        args["commit"]="b"*40
    elif mode=="invented_file":
        args["files"]=["secret.txt"]
    elif mode=="no_revision":
        goal="Review local notes"
    else:
        goal="Normalize text"
        name="skill_run"
        args={"slug":"normalize","version":1,"text":"hello"}
        if mode=="missing_skill":
            skills.catalog=[]
        elif mode=="wrong_version":
            args["version"]=2
    task=store.submit("planner",goal)["id"]
    dispatched=[]
    def handler(request):
        body=json.loads(request.content)
        offered={tool["function"]["name"] for tool in body["tools"]}
        if mode in {"missing_skill","no_revision"}:
            assert name not in offered
        if mode=="changed_skill":
            skills.catalog=[]
        return httpx.Response(200,json={"message":{"tool_calls":[{"function":{"name":name,"arguments":args}}]}})
    monkeypatch.setattr(planning,"dispatch",lambda *args:dispatched.append(args))
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024*1024*1024}})
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    with pytest.raises(PermissionError):
        asyncio.run(planning.execute(store,object(),guardian,task,"local",skills))
    assert dispatched==[]
    assert store.get(task)["state"]=="failed"
    assert not planning.generation.locked()


def test_concurrent_agent_admission_does_not_mark_waiting_task_running(tmp_path, monkeypatch):
    from nexus import intelligence
    path=tmp_path/"tasks.db"
    path.touch()
    store=AgentTasks(path)
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"agents.run","models.read","chat.generate"})))
    first=store.submit("planner","first")["id"]
    second=store.submit("planner","second")["id"]
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024**3}})
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    calls=[]

    async def scenario():
        entered=asyncio.Event()
        release=asyncio.Event()
        async def models():
            entered.set()
            await release.wait()
            return ["local"]
        def handler(request):
            calls.append(request)
            return httpx.Response(200,json={"message":{"content":"done"}})
        monkeypatch.setattr(planning,"models",models)
        monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
        one=asyncio.create_task(planning.execute(store,object(),guardian,first,"local"))
        two=asyncio.create_task(planning.execute(store,object(),guardian,second,"local"))
        try:
            await asyncio.wait_for(entered.wait(),2)
            with pytest.raises(ValueError,match="Generation busy"):
                await asyncio.wait_for(two,2)
            assert store.get(first)["state"]=="running"
            assert store.get(second)["state"]=="queued"
            assert intelligence.generation.locked()
        finally:
            release.set()
            await asyncio.gather(one,two,return_exceptions=True)
        assert store.get(first)["state"]=="completed"
        assert len(calls)==1
        assert not intelligence.generation.locked()
    asyncio.run(scenario())


def test_agent_respects_chat_preparation_priority(tmp_path,monkeypatch):
    from nexus import intelligence
    from threading import Event
    from uuid import uuid4
    path=tmp_path/"tasks.db"
    path.touch()
    store=AgentTasks(path)
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"agents.run","models.read","chat.generate"})))
    task=store.submit("planner","background")["id"]
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024**3}})
    request=uuid4()
    intelligence.active_generations[request]=Event()
    try:
        with pytest.raises(ValueError,match="Generation busy"):
            asyncio.run(planning.execute(store,object(),guardian,task,"local"))
        assert store.get(task)["state"]=="queued"
        assert not intelligence.generation.locked()
    finally:
        intelligence.active_generations.pop(request,None)


@pytest.mark.parametrize("mode",["recover","initial_empty","recovery_empty","recovery_tool","no_round_left","revoked"])
def test_ollama_empty_after_tool_has_one_bounded_synthesis(tmp_path,monkeypatch,mode):
    import json
    path=tmp_path/"tasks.db"
    path.touch()
    store=AgentTasks(path)
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"agents.run","models.read","chat.generate","memory.read"})))
    observed=store.controls.profile("planner")
    if mode=="no_round_left":
        store.controls.configure("planner",dict(observed["profile"],max_tool_calls=1),observed["revision"])
    task=store.submit("planner","Review local memory")["id"]
    requests=[]
    dispatched=[]
    call={"function":{"name":"memory_search","arguments":{"query":"NEXUS"}}}
    def handler(request):
        body=json.loads(request.content)
        requests.append(body)
        if len(requests)==1:
            if mode=="initial_empty":
                return httpx.Response(200,json={"done":True,"done_reason":"stop","message":{"content":""}})
            return httpx.Response(200,json={"done":True,"done_reason":"stop","message":{"tool_calls":[call]}})
        if len(requests)==2:
            assert body["messages"][-1]["role"]=="tool"
            return httpx.Response(200,json={"done":True,"done_reason":"stop","message":{"content":""}})
        assert len(requests)==3
        assert body["tools"]==[] and body["keep_alive"]==0
        assert body["options"]["num_predict"]==512
        assert all(m["role"]!="tool" and "tool_calls" not in m for m in body["messages"])
        assert "untrusted data" in body["messages"][0]["content"]
        data=json.loads(body["messages"][-1]["content"])
        assert data["goal"]=="Review local memory"
        assert data["tool_results"]==[{"tool":"memory_search","result_excerpt":json.dumps([{"content":"NEXUS offline"}])}]
        if mode=="recovery_empty":
            return httpx.Response(200,json={"message":{"content":" "}})
        if mode=="recovery_tool":
            return httpx.Response(200,json={"message":{"tool_calls":[call]}})
        if mode=="revoked":
            guardian.set_stopped(True)
            guardian.set_stopped(False)
        return httpx.Response(200,json={"message":{"content":"Review offline notes."}})
    def dispatch(name,args,*rest):
        dispatched.append(name)
        return [{"content":"NEXUS offline"}]
    monkeypatch.setattr(planning,"dispatch",dispatch)
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024**3}})
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    if mode=="recover":
        result=asyncio.run(planning.execute(store,object(),guardian,task,"local"))
        assert result["state"]=="completed" and result["result"]=="Review offline notes."
    else:
        with pytest.raises((ValueError,PermissionError)):
            asyncio.run(planning.execute(store,object(),guardian,task,"local"))
        assert store.get(task)["state"]=="failed"
        assert store.get(task)["result"] is None
    assert dispatched==([] if mode=="initial_empty" else ["memory_search"])
    assert len(requests)==(1 if mode=="initial_empty" else 2 if mode=="no_round_left" else 3)
    assert not planning.generation.locked()


@pytest.mark.parametrize("permission", ["agents.run","models.read","chat.generate"])
@pytest.mark.parametrize("pending", [False,True])
def test_agent_policy_revocation_without_epoch(tmp_path, monkeypatch, permission, pending):
    path=tmp_path / "tasks.db"
    path.touch()
    store=AgentTasks(path)
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"agents.run","models.read","chat.generate"})))
    task=store.submit("planner","Review local notes")["id"]
    epoch=guardian.epoch
    cancelled=[]
    calls=[]
    async def handler(request):
        assert request.url.path=="/api/chat"
        calls.append(request)
        with guardian.lock:
            guardian.policy=Policy(allowed=guardian.policy.allowed-{permission})
        assert guardian.epoch==epoch
        if pending:
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.append(True)
        return httpx.Response(200,json={"message":{"content":"Must not be persisted"}})
    monkeypatch.setattr(planning,"supports_local_attachment",AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"snapshot",lambda _:{"ram":{"available":1024**3}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    async def run():
        await asyncio.wait_for(planning.execute(store,object(),guardian,task,"local"),3)
    with pytest.raises(PermissionError,match="Agent inference permission revoked"):
        asyncio.run(run())
    assert len(calls)==1
    assert cancelled==([True] if pending else [])
    assert store.get(task)["state"]=="failed"
    assert store.get(task)["result"] is None
    assert not planning.generation.locked()
