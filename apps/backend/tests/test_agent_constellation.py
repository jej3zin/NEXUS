import pytest
from nexus.agent_controls import AgentControls, CATALOG
from nexus.schema import initialize_schema


def test_bulk_optional_availability_is_atomic_and_persistent(tmp_path):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    controls = AgentControls(path)
    assert all(controls.enabled(agent) for agents in CATALOG.values() for agent in agents)
    prior = controls.ticket("planner")
    controls.set("all_optional", "optional", False)
    restored = AgentControls(path)
    assert all(not restored.enabled(agent) for agents in CATALOG.values() for agent in agents)
    with pytest.raises(PermissionError):
        restored.ticket("planner")
    restored.set("all_optional", "optional", True)
    assert restored.ticket("planner") != prior
    assert all(restored.enabled(agent) for agents in CATALOG.values() for agent in agents)
    for name in ("guardian", "audit", "core"):
        with pytest.raises(ValueError):
            restored.set("agent", name, False)
        with pytest.raises(ValueError):
            restored.set("all_optional", name, False)


def test_pause_resume_requires_new_execution_and_disable_revokes(tmp_path):
    from nexus.agents import AgentTasks
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    store = AgentTasks(path)
    task = store.submit("planner", "Plan")
    assert store.pause(task["id"])
    assert store.get(task["id"])["state"] == "paused"
    assert not store.transition(task["id"], "queued", "running")
    assert store.resume(task["id"])
    assert store.get(task["id"])["state"] == "queued"
    assert store.transition(task["id"], "queued", "running")
    assert store.pause(task["id"])
    assert not store.resume(task["id"])
    assert not store.transition(task["id"], "running", "completed", "stale")
    assert store.transition(task["id"], "pausing", "paused")
    store.controls.set("agent", "planner", False)
    assert store.get(task["id"])["state"] == "interrupted"
    store.controls.set("agent", "planner", True)
    assert not store.resume(task["id"])


def test_project_handoff_is_real_and_requires_accepted_dependency(tmp_path):
    from nexus.agents import AgentTasks
    from nexus.guardian import Policy, RuntimeGuardian
    from nexus.projects import ProjectStore
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "projects.read","projects.propose","projects.review","projects.run","agents.read","agents.run"
    })))
    agents = AgentTasks(path)
    projects = ProjectStore(path)
    def task(key, role, deps):
        return {"key":key,"title":key,"acceptance":"Review result","depends_on":deps,
                "kind":"agent","arguments":{"role":role,"goal":"Goal "+key}}
    project=projects.create(guardian,"Collaboration",[task("plan","planner",[]),task("review","reviewer",["plan"])])["id"]
    projects.transition(guardian,project,"approve",True)
    assert projects.collaborations(guardian)==[]
    assert projects.collaboration_activity(guardian)==[]
    projects.run(guardian,None,project,"plan",True,lambda _:None,agents)
    with pytest.raises(ValueError):
        projects.run(guardian,None,project,"review",True,lambda _:None,agents)
    projects.finish(guardian,project,"plan","Accepted",True)
    result=projects.run(guardian,None,project,"review",True,lambda _:None,agents)
    assert projects.collaboration_activity(guardian)==[]
    review=next(t for t in result["tasks"] if t["key"]=="review")
    assert review["result"]["accepted_inputs"][0]["agent"]=="planner"
    assert "Goal plan" in review["result"]["result"]
    assert projects.collaborations(guardian)[0]["target"]=="reviewer"
    assert projects.collaborations(guardian)[0]["completed"]==1
    assert any(e["action"]=="agent_handoff" for e in projects.audit(guardian,project))
    projects.finish(guardian,project,"review","Accepted",True)
    assert projects.collaborations(guardian)[0]["project_state"]=="completed"


def test_individual_profile_persistence_and_revocation(tmp_path):
    from nexus.agents import AgentTasks
    path=tmp_path/"nexus.db"
    initialize_schema(path)
    store=AgentTasks(path)
    controls=store.controls
    original=controls.profile("planner")
    reviewer=controls.profile("reviewer")
    task=store.submit("planner","Plan")
    assert store.transition(task["id"],"queued","running")
    profile=dict(original["profile"],tools=["memory_search"],max_tool_calls=1,timeout_seconds=10)
    updated=controls.configure("planner",profile,original["revision"])
    assert updated["revision"]>original["revision"]
    assert store.get(task["id"])["state"]=="stopping"
    assert controls.profile("reviewer")==reviewer
    assert AgentControls(path).profile("planner")==updated
    assert controls.profile_history("planner")[0]["revision"]==updated["revision"]
    with pytest.raises(ValueError):
        controls.configure("planner",profile,original["revision"])
    with pytest.raises(ValueError):
        controls.configure("planner",dict(profile,tools=["network.fetch"]),updated["revision"])
    with pytest.raises(ValueError):
        controls.configure("planner",dict(profile,cpu_threads=100),updated["revision"])


def test_schema_v3_upgrades_preserving_agent_preferences(tmp_path):
    import sqlite3
    from nexus.schema import SCHEMA_VERSION
    path=tmp_path/"nexus.db"
    initialize_schema(path)
    controls=AgentControls(path)
    controls.set("agent","planner",False)
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE agent_profile_events")
        db.execute("DROP TABLE agent_profiles")
        db.execute("UPDATE schema_version SET version=3")
    initialize_schema(path)
    assert not AgentControls(path).enabled("planner")
    assert AgentControls(path).profile("planner")["profile"]["max_tool_calls"]==3
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone()[0]==SCHEMA_VERSION


def test_execution_audit_records_transitions_without_content(tmp_path):
    from nexus.agents import AgentTasks
    path=tmp_path/"nexus.db"
    initialize_schema(path)
    store=AgentTasks(path)
    task=store.submit("planner","private text")
    assert store.transition(task["id"],"queued","running")
    assert store.pause(task["id"])
    assert store.transition(task["id"],"pausing","paused")
    assert store.resume(task["id"])
    store.controls.set("agent","planner",False)
    evidence=store.execution_evidence("planner")
    assert evidence["states"]=={"interrupted":1}
    assert [row["state"] for row in reversed(evidence["events"])]==["queued","running","pausing","paused","queued","interrupted"]
    assert all(row["task_id"]==task["id"] for row in evidence["events"])
    assert "private text" not in str(evidence)
    assert evidence["model_improvement_verified"] is False
    assert store.execution_evidence("reviewer")["events"]==[]


def test_schema_v4_upgrades_audit_without_fake_events(tmp_path):
    import sqlite3
    from nexus.agents import AgentTasks
    path=tmp_path/"nexus.db"
    initialize_schema(path)
    store=AgentTasks(path)
    task=store.submit("reviewer","Previously queued")
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER agent_task_created")
        db.execute("DROP TRIGGER agent_task_transition")
        db.execute("DROP TABLE agent_execution_events")
        db.execute("UPDATE schema_version SET version=4")
    initialize_schema(path)
    store=AgentTasks(path)
    assert store.execution_evidence("reviewer")["events"]==[]
    assert store.pause(task["id"])
    assert store.execution_evidence("reviewer")["events"][0]["state"]=="paused"
