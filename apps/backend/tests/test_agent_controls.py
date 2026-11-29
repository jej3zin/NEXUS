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
