import asyncio
import json
from unittest.mock import AsyncMock
import httpx
from nexus import agent_planning as planning
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.skills import SkillStore


def test_agent_discovers_and_invokes_approved_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(planning, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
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
            return httpx.Response(200,json={"message":{"tool_calls":[{"function":{"name":"skill_run","arguments":{"slug":"normalize","version":1,"text":"  hello  world "}}}]}})
        assert tool["tool_name"] == "skill_run"
        assert json.loads(tool["content"])["output"] == {"text":"hello world"}
        return httpx.Response(200,json={"message":{"content":"hello world"}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    result = asyncio.run(planning.execute(tasks,memory,guardian,task,"local",skills))
    assert result["state"] == "completed" and result["result"] == "hello world"
    assert len(calls) == 3
