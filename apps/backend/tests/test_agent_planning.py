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
    def handler(request):
        assert request.url.path == "/api/chat"
        return httpx.Response(200,json={"message":{"content":"Personalized plan"}})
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
