import asyncio
import json
from unittest.mock import AsyncMock
import httpx
import pytest
from nexus import agent_planning as planning
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.skills import SkillStore


@pytest.mark.parametrize("mode", ["valid", "unknown", "version", "revoked"])
def test_agent_discovers_and_invokes_approved_skill(tmp_path, monkeypatch, mode):
    path = tmp_path / "nexus.db"
    path.touch()
    memory = MemoryStore(path)
    memory.initialize()
    learning = LearningStore(path)
    source = learning.propose("feedback", "Normalize text", "user", 0.5)
    learning.review(source["id"], "approved", "Checked")
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "agents.run","models.read","chat.generate","learning.read","skills.read",
        "skills.propose","skills.evaluate","skills.review","skills.activate","skills.run"})))
    skills = SkillStore(path)
    skills.propose(guardian, learning, "normalize", "Normalize text", "text.normalize", source["id"])
    skills.validate(guardian, "normalize", 1)
    skills.review(guardian, "normalize", 1, "approved", "Checked", True)
    skills.activate(guardian, "normalize", 1, True)
    tasks = AgentTasks(path)
    task = tasks.submit("planner", "Normalize the phrase hello world")["id"]
    calls = []
    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        names = {t["function"]["name"] for t in body["tools"]}
        assert "skill_activate" not in names and "skill_propose" not in names
        if len(calls) == 1:
            assert "skill_list" in names and "skill_run" in names
            return httpx.Response(200,json={"message":{"tool_calls":[{"function":{"name":"skill_list","arguments":{}}}]}})
        tool = body["messages"][-1]
        if len(calls) == 2:
            assert tool["tool_name"] == "skill_list"
            assert json.loads(tool["content"])[0]["slug"] == "normalize"
            if mode == "revoked":
                skills.deactivate(guardian, "normalize", 1, True)
            return httpx.Response(200,json={"message":{"tool_calls":[{"function":{"name":"skill_run","arguments":{"slug":"invented" if mode == "unknown" else "normalize","version":2 if mode == "version" else 1,"text":"  hello  world "}}}]}})
        assert tool["tool_name"] == "skill_run"
        if mode == "valid":
            assert json.loads(tool["content"])["output"] == {"text":"hello world"}
        else:
            assert "Skill request rejected" in json.loads(tool["content"])["error"]
        return httpx.Response(200,json={"message":{"content":"hello world"}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    result = asyncio.run(planning.execute(tasks,memory,guardian,task,"local",skills))
    assert result["state"] == "completed" and result["result"] == "hello world"
    assert len(calls) == 3


@pytest.mark.parametrize("mode", ["empty", "denied", "bad_memory"])
def test_unavailable_tools_do_not_dispatch(tmp_path, monkeypatch, mode):
    path = tmp_path / "nexus.db"
    path.touch()
    memory = MemoryStore(path)
    memory.initialize()
    skills = SkillStore(path)
    actions = {"agents.run", "models.read", "chat.generate", "memory.read"}
    if mode != "denied":
        actions.update({"skills.read", "skills.run"})
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset(actions)))
    tasks = AgentTasks(path)
    item = tasks.submit("planner", "Use memory_search to review local notes")
    calls, observed = [], []
    original = planning.dispatch

    def observe(name, *a, **kw):
        observed.append(name)
        return original(name, *a, **kw)

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 1:
            assert {t["function"]["name"] for t in body["tools"]} == {"memory_search"}
            assert "skill_run" not in body["messages"][0]["content"]
            bad = {"name":"memory_search","arguments":{"query":""}} if mode == "bad_memory" else {
                "name":"skill_run","arguments":{"slug":"invented","version":1,"text":"notes"}}
            return httpx.Response(200, json={"message":{"tool_calls":[{"function":bad},
                {"function":{"name":"memory_search","arguments":{"query":"notes"}}}]}})
        assert "rejected" in body["messages"][-2]["content"]
        return httpx.Response(200, json={"message":{"content":"Local review plan"}})

    monkeypatch.setattr(planning, "dispatch", observe)
    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    monkeypatch.setattr(planning, "snapshot", lambda _: {"ram": {"available": 1024**3}})
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    result = asyncio.run(planning.execute(tasks, memory, guardian, item["id"], "local", skills))
    assert result["state"] == "completed"
    assert observed == ["memory_search"]
    assert len(calls) == 2
