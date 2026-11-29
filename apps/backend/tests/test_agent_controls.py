import pytest
from nexus.agents import AgentTasks

def test_availability(tmp_path):
    path = tmp_path / "test.db"
    path.touch()
    store = AgentTasks(path)
    assert store.controls.enabled("planner")
    queued = store.submit("planner", "goal")
    running = store.submit("planner", "another goal")
    assert store.transition(running["id"], "queued", "running")
    store.controls.set("area", "planning", False)
    assert store.get(queued["id"])["state"] == "interrupted"
    assert store.get(running["id"])["state"] == "stopping"
    with pytest.raises(PermissionError):
        store.submit("planner", "blocked")
    assert store.controls.enabled("reviewer")
    store.controls.set("agent", "planner", False)
    store.controls.set("area", "planning", True)
    assert not AgentTasks(path).controls.enabled("planner")
    store.controls.set("agent", "planner", True)
    assert not store.transition(queued["id"], "queued", "running")
    assert store.submit("planner", "new")["state"] == "queued"


def test_reenable_does_not_reuse_old_availability_ticket(tmp_path):
    path = tmp_path / "test.db"
    path.touch()
    store = AgentTasks(path)
    prior = store.controls.ticket("planner")
    reviewer_ticket = store.controls.ticket("reviewer")
    store.controls.set("area", "planning", False)
    with pytest.raises(PermissionError):
        store.controls.ticket("planner")
    store.controls.set("area", "planning", True)
    assert store.controls.ticket("planner") != prior
    assert store.controls.ticket("reviewer") == reviewer_ticket


def test_guardian_and_planner_preview_respect_availability(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    from fastapi.testclient import TestClient
    from nexus import projects_api
    from nexus.main import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = "/api/v1/agents/availability"
    fake = AsyncMock(return_value={"tasks": [], "plan": {}})
    monkeypatch.setattr(projects_api, "preview", fake)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get(path).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        change = {"kind": "area", "name": "planning", "enabled": False}
        assert client.put(path, json=change).status_code == 200
        proposal = {"objective": "Organizar notas", "model": "fixture", "confirmed": True}
        assert client.post("/api/v1/projects/preview", json=proposal).status_code == 403
        fake.assert_not_awaited()
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.put(path, json=dict(change, enabled=True)).status_code == 403
