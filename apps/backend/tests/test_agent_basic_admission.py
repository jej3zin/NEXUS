from threading import RLock
from types import SimpleNamespace

import pytest
from nexus.agents import AgentTasks
from nexus.schema import initialize_schema
from nexus import resources


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    store = AgentTasks(path)
    guardian = SimpleNamespace(epoch=0, lock=RLock(), require=lambda action: None)
    return store, guardian


def test_basic_advisory_rejects_insufficient_individual_ram(setup, monkeypatch):
    store, guardian = setup
    observed = store.controls.profile("planner")
    store.controls.configure("planner", dict(observed["profile"], minimum_available_ram_mib=2048), observed["revision"])
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"available": 1024 * 1024 * 1024}})
    task = store.submit("planner", "Plan safely")
    with pytest.raises(PermissionError, match="Insufficient available RAM"):
        store.run(task["id"], guardian)
    assert store.get(task["id"])["state"] == "queued"
    other = store.submit("reviewer", "Review safely")
    assert store.run(other["id"], guardian)["state"] == "completed"


def test_basic_advisory_discards_result_after_profile_revision(setup, monkeypatch):
    store, guardian = setup
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"available": 1024 * 1024 * 1024}})
    task = store.submit("planner", "Plan safely")
    original = store.advisory

    def revoke(agent, goal):
        observed = store.controls.profile(agent)
        store.controls.configure(agent, dict(observed["profile"], max_tool_calls=0), observed["revision"])
        return original(agent, goal)

    monkeypatch.setattr(store, "advisory", revoke)
    with pytest.raises(PermissionError):
        store.run(task["id"], guardian)
    assert store.get(task["id"])["state"] == "interrupted"
    assert store.get(task["id"])["result"] is None
