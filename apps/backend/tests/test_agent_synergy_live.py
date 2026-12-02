"""Integration of actual project claims with the specialist activity projection."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.projects import ProjectStore
from nexus.schema import initialize_schema


@pytest.mark.parametrize("revoke", [False, True])
def test_live_handoff_and_profile_revocation(tmp_path, monkeypatch, revoke):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "projects.read", "projects.propose", "projects.review", "projects.run",
        "agents.read", "agents.run",
    })))
    agents = AgentTasks(path)
    projects = ProjectStore(path)
    monkeypatch.setattr("nexus.resources.snapshot", lambda _: {"ram": {"available": 1024**3}})

    def task(key, role, dependencies):
        return {"key": key, "title": key, "acceptance": "Review result",
                "depends_on": dependencies, "kind": "agent",
                "arguments": {"role": role, "goal": "Goal " + key}}

    project = projects.create(guardian, "Handoff", [
        task("plan", "planner", []), task("review", "reviewer", ["plan"]),
    ])["id"]
    projects.transition(guardian, project, "approve", True)
    projects.run(guardian, None, project, "plan", True, lambda _: None, agents)
    projects.finish(guardian, project, "plan", "Accepted", True)
    entered, release = Event(), Event()
    original = agents.advisory

    def wait_for_release(agent, goal):
        entered.set()
        if not release.wait(3):
            raise TimeoutError("Test failed to release advisory")
        return original(agent, goal)

    monkeypatch.setattr(agents, "advisory", wait_for_release)
    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(projects.run, guardian, None, project, "review", True, lambda _: None, agents)
        try:
            assert entered.wait(2)
            activity = pool.submit(projects.collaboration_activity, guardian).result(timeout=1)
            assert len(activity) == 1
            assert activity[0]["target"] == "reviewer"
            assert activity[0]["sources"] == [{"agent": "planner", "task_key": "plan"}]
            assert activity[0]["completed"] == 1 and activity[0]["total"] == 2
            assert projects.collaborations(guardian) == []
            if revoke:
                observed = agents.controls.profile("reviewer")
                agents.controls.configure("reviewer", dict(observed["profile"], max_tool_calls=0), observed["revision"])
        finally:
            release.set()
        if revoke:
            with pytest.raises(PermissionError):
                future.result(timeout=2)
        else:
            future.result(timeout=2)
    assert projects.collaboration_activity(guardian) == []
    review = next(t for t in projects.get(guardian, project)["tasks"] if t["key"] == "review")
    if revoke:
        assert review["state"] == "failed" and review["result"] is None
        assert projects.collaborations(guardian) == []
        assert not any(event["action"] == "agent_handoff" for event in projects.audit(guardian, project))
    else:
        assert review["state"] == "awaiting_review"
        assert projects.collaborations(guardian)[0]["target"] == "reviewer"
