import sqlite3
import pytest
from nexus.guardian import RuntimeGuardian, Policy
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.skills import SkillStore
from nexus.projects import ProjectStore, validate_graph

ACTIONS={"projects.read","projects.propose","projects.review","projects.control","projects.run",
         "skills.propose","skills.evaluate","skills.review","skills.activate","skills.run","learning.read",
         "guardian.stop","guardian.resume","skills.read","agents.run"}


def task(key, deps=(), kind="manual", arguments=None):
    return {"key":key,"title":key,"acceptance":"Review result","depends_on":list(deps),
            "kind":kind,"arguments":{} if arguments is None else arguments}


@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"nexus.db"
    sqlite3.connect(path).close()
    g=RuntimeGuardian(path,Policy(allowed=frozenset(ACTIONS)))
    MemoryStore(path).initialize()
    learning=LearningStore(path)
    source=learning.propose("feedback","Normalize text","user",0.5)
    learning.review(source["id"],"approved","Reviewed")
    skills=SkillStore(path)
    skills.propose(g,learning,"normalize","Normalize text","text.normalize",source["id"])
    skills.validate(g,"normalize",1)
    skills.review(g,"normalize",1,"approved","Checked",True)
    skills.activate(g,"normalize",1,True)
    return ProjectStore(path),g,skills


def skill_task(key="execute",deps=()):
    return task(key,deps,"skill",{"slug":"normalize","version":1,"text":"  hello   world "})


def project(setup,tasks):
    store,g,_=setup
    p=store.create(g,"Test project",tasks)
    return p["id"]


@pytest.mark.parametrize("tasks",[
    [],[task("a",["b"])],[task("a",["a"])],[task("a",["b"]),task("b",["a"])],
    [task("a"),task("a")],[task("a",kind="shell")],[task("a",arguments={"command":"x"})],
    [task("a",kind="skill",arguments={"slug":"x","version":True,"text":"x"})],
    [task("a",kind="skill",arguments={"slug":"x","version":1,"text":"x","command":"x"})],
    [task("a",["b","b"]),task("b")],
])
def test_invalid_graph(tasks):
    with pytest.raises(ValueError):
        validate_graph(tasks)


def test_graph_order():
    assert validate_graph([task("c",["b"]),task("b",["a"]),task("a")])==["a","b","c"]


def test_lifecycle_dependencies_and_acceptance(setup):
    store,g,skills=setup
    p=project(setup,[task("prepare"),skill_task(deps=["prepare"]),task("review",["execute"])])
    with pytest.raises(ValueError):
        store.finish(g,p,"prepare","checked",True)
    with pytest.raises(PermissionError):
        store.transition(g,p,"approve",False)
    store.transition(g,p,"approve",True,skills)
    with pytest.raises(ValueError):
        store.run(g,skills,p,"execute",True,lambda _:None)
    assert store.finish(g,p,"prepare","checked",True)["completed"]==1
    result=store.run(g,skills,p,"execute",True,lambda _:None)
    executed=next(t for t in result["tasks"] if t["key"]=="execute")
    assert executed["state"]=="awaiting_review"
    assert executed["result"]["output"]=={"text":"hello world"}
    with pytest.raises(ValueError):
        store.finish(g,p,"review","checked",True)
    with pytest.raises(ValueError):
        store.run(g,skills,p,"execute",True,lambda _:None)
    store.finish(g,p,"execute","checked",True)
    final=store.finish(g,p,"review","checked",True)
    assert final["state"]=="completed" and final["progress_percent"]==100
    assert store.audit(g,p)[0]["action"]=="completed"


def test_resource_denial_no_claim(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True,skills)
    def reject(_):
        raise RuntimeError("No RAM")
    with pytest.raises(RuntimeError):
        store.run(g,skills,p,"execute",True,reject)
    assert store.get(g,p)["tasks"][0]["attempts"]==0


def test_explicit_retry_budget(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True,skills)
    skills.deactivate(g,"normalize",1,True)
    for attempt in (1,2):
        with pytest.raises(PermissionError):
            store.run(g,skills,p,"execute",True,lambda _:None)
        assert store.get(g,p)["tasks"][0]["attempts"]==attempt
        if attempt==1:
            with pytest.raises(PermissionError):
                store.reconcile(g,p,"execute",False)
            store.reconcile(g,p,"execute",True,store.get(g,p)["recovery"]["retry"].get("execute"))
    with pytest.raises(ValueError):
        store.reconcile(g,p,"execute",True,store.get(g,p)["recovery"]["retry"].get("execute"))


def test_recovery_requires_resume_and_retry(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True,skills)
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE strategic_tasks SET state='running',attempts=1,claim='lost' WHERE project_id=?",(p,))
    reopened=ProjectStore(store.path)
    state=reopened.get(g,p)
    assert state["state"]=="paused" and state["tasks"][0]["state"]=="interrupted"
    with pytest.raises(ValueError):
        reopened.run(g,skills,p,"execute",True,lambda _:None)
    reopened.transition(g,p,"resume",True,skills,reopened.get(g,p)["recovery"]["resume"])
    with pytest.raises(ValueError):
        reopened.run(g,skills,p,"execute",True,lambda _:None)
    reopened.reconcile(g,p,"execute",True,reopened.get(g,p)["recovery"]["retry"].get("execute"))
    assert reopened.run(g,skills,p,"execute",True,lambda _:None)["tasks"][0]["attempts"]==2


def test_pause_during_execution_discards_result(setup,monkeypatch):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True,skills)
    real=skills.run
    def interrupted(*args,**kwargs):
        result=real(*args,**kwargs)
        store.transition(g,p,"pause",True)
        store.transition(g,p,"resume",True,skills,store.get(g,p)["recovery"]["resume"])
        store.reconcile(g,p,"execute",True,store.get(g,p)["recovery"]["retry"].get("execute"))
        with pytest.raises(ValueError,match="busy"):
            store.run(g,skills,p,"execute",True,lambda _:None)
        return result
    monkeypatch.setattr(skills,"run",interrupted)
    with pytest.raises(PermissionError):
        store.run(g,skills,p,"execute",True,lambda _:None)
    state=store.get(g,p)["tasks"][0]
    assert state["state"]=="pending" and state["result"] is None and state["attempts"]==1


def test_guardian_revocation_discards_result(setup,monkeypatch):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True,skills)
    real=skills.run
    def revoked(*args,**kwargs):
        result=real(*args,**kwargs)
        g.set_stopped(True)
        g.set_stopped(False)
        return result
    monkeypatch.setattr(skills,"run",revoked)
    with pytest.raises(PermissionError):
        store.run(g,skills,p,"execute",True,lambda _:None)
    assert store.get(g,p)["tasks"][0]["state"]=="failed"


def test_cancel_preserves_completed_tasks(setup):
    store,g,skills=setup
    p=project(setup,[task("first"),task("second",["first"])])
    store.transition(g,p,"approve",True,skills)
    store.finish(g,p,"first","checked",True)
    state=store.transition(g,p,"cancel",True)
    assert state["state"]=="cancelled"
    assert [t["state"] for t in state["tasks"]]==["completed","cancelled"]
    with pytest.raises(ValueError):
        store.transition(g,p,"resume",True,skills,store.get(g,p)["recovery"]["resume"])


def test_guardian_denial(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True,skills)
    g.set_stopped(True)
    with pytest.raises(PermissionError):
        store.run(g,skills,p,"execute",True,lambda _:None)
    g.set_stopped(False)
    assert store.get(g,p)["tasks"][0]["attempts"]==0


def test_approval_requires_active_skill(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    skills.deactivate(g,"normalize",1,True)
    with pytest.raises(PermissionError):
        store.transition(g,p,"approve",True,skills)
    assert store.get(g,p)["state"]=="draft"


@pytest.fixture
def available_ram(monkeypatch):
    monkeypatch.setattr("nexus.resources.snapshot", lambda _: {"effective_ram":{"available":2**30}})


@pytest.mark.parametrize("effective", [None, {"available": 128 * 1024**2}])
def test_agent_budget_checked_before_formal_attempt(setup, monkeypatch, effective):
    from nexus.agents import AgentTasks
    store, guardian, skills = setup
    agents = AgentTasks(store.path)
    ident = project(setup, [task("review", kind="agent", arguments={"role":"reviewer","goal":"Review"})])
    store.transition(guardian, ident, "approve", True, skills)
    monkeypatch.setattr("nexus.resources.snapshot", lambda _: {
        "ram": {"available": 8 * 1024**3}, "effective_ram": effective})
    with pytest.raises(PermissionError, match="RAM"):
        store.run(guardian, skills, ident, "review", True, lambda _: None, agents)
    assert store.get(guardian, ident)["attempts_used"] == 0
    queued = agents.submit("reviewer", "Review")["id"]
    with pytest.raises(PermissionError, match="RAM"):
        agents.run(queued, guardian)
    assert agents.get(queued)["state"] == "queued"


def test_batch_budget_and_advisory_role(setup, available_ram):
    from nexus.agents import AgentTasks
    store,g,skills=setup
    agents=AgentTasks(store.path)
    p=store.create(g,"Project",[
        skill_task("first"),
        task("second",kind="agent",arguments={"role":"reviewer","goal":"Review risks"}),
        skill_task("third")],
        {"max_attempts":2,"milestones":["second"],"risks":["Unverified input"]})["id"]
    store.transition(g,p,"approve",True,skills)
    with pytest.raises(ValueError):
        store.batch(g,skills,agents,p,["first","second","third"],True,lambda _:None)
    result=store.batch(g,skills,agents,p,["first","second"],True,lambda _:None)
    assert result["attempts_used"]==2
    assert result["tasks"][1]["result"]["agent"]=="reviewer"
    assert agents.list()==[]
    with pytest.raises(ValueError):
        store.run(g,skills,p,"third",True,lambda _:None,agents)
    result=store.finish(g,p,"second","Checked",True)
    assert result["milestones"]==[{"key":"second","completed":True}]


def test_revision_checkpoint_and_supersession(setup):
    store,g,skills=setup
    parent=project(setup,[task("first"),task("second",["first"])])
    store.transition(g,parent,"approve",True,skills)
    store.finish(g,parent,"first","Original evidence",True)
    store.transition(g,parent,"pause",True,skills)
    learning=LearningStore(store.path)
    source=learning.propose("feedback","Adapt plan","user",0.5)
    learning.review(source["id"],"approved","Checked")
    meta={"parent":parent,"reason":"Revise scope","feedback_id":source["id"]}
    # Feedback must be approved; creating draft never supersedes predecessor.
    child=store.create(g,"Revised",[task("next")],meta,learning)
    assert child["plan"]["feedback_digest"]
    assert store.get(g,parent)["state"]=="paused"
    store.transition(g,parent,"resume",True,skills,store.get(g,parent)["recovery"]["resume"])
    store.transition(g,parent,"pause",True,skills)
    with pytest.raises(ValueError):
        store.transition(g,child["id"],"approve",True,skills)
    child=store.create(g,"Revised",[task("next")],meta,learning)
    store.transition(g,child["id"],"approve",True,skills)
    previous=store.get(g,parent)
    assert previous["state"]=="superseded" and previous["completed"]==1
    assert store.get(g,child["id"])["completed"]==0
    with pytest.raises(ValueError):
        store.transition(g,parent,"resume",True,skills,store.get(g,parent)["recovery"]["resume"])


def test_batch_revocation_between_tasks(setup,monkeypatch):
    store,g,skills=setup
    p=project(setup,[skill_task("first"),skill_task("second")])
    store.transition(g,p,"approve",True,skills)
    original=store._run
    def interrupted(*args,**kwargs):
        result=original(*args,**kwargs)
        store.transition(g,p,"pause",True,skills)
        store.transition(g,p,"resume",True,skills,store.get(g,p)["recovery"]["resume"])
        return result
    monkeypatch.setattr(store,"_run",interrupted)
    with pytest.raises(PermissionError):
        store.batch(g,skills,None,p,["first","second"],True,lambda _:None)
    result=store.get(g,p)
    assert result["tasks"][0]["state"]=="awaiting_review"
    assert result["tasks"][1]["attempts"]==0


def test_disabled_agent_cannot_run_indirectly_or_admit_batch(setup, available_ram):
    from nexus.agents import AgentTasks

    store, guardian, skills = setup
    agents = AgentTasks(store.path)
    ident = store.create(guardian, "Review", [
        skill_task("first"),
        task("second", kind="agent", arguments={"role": "reviewer", "goal": "Review risks"}),
    ])["id"]
    store.transition(guardian, ident, "approve", True, skills)
    agents.controls.set("area", "review", False)
    with pytest.raises(PermissionError):
        store.run(guardian, skills, ident, "second", True, lambda _: None, agents)
    with pytest.raises(PermissionError):
        store.batch(guardian, skills, agents, ident, ["first", "second"], True, lambda _: None)
    assert store.get(guardian, ident)["attempts_used"] == 0

    agents.controls.set("area", "review", True)
    store.run(guardian, skills, ident, "second", True, lambda _: None, agents)
    assert store.get(guardian, ident)["attempts_used"] == 1


def test_agent_reenabled_mid_batch_is_not_automatically_run(setup, monkeypatch, available_ram):
    from nexus.agents import AgentTasks

    store, guardian, skills = setup
    agents = AgentTasks(store.path)
    ident = store.create(guardian, "Review", [
        skill_task("first"),
        task("second", kind="agent", arguments={"role": "reviewer", "goal": "Review risks"}),
    ])["id"]
    store.transition(guardian, ident, "approve", True, skills)
    original_run = skills.run

    def change_availability(*args, **kwargs):
        result = original_run(*args, **kwargs)
        agents.controls.set("agent", "reviewer", False)
        agents.controls.set("agent", "reviewer", True)
        return result

    monkeypatch.setattr(skills, "run", change_availability)
    with pytest.raises(PermissionError, match="availability changed"):
        store.batch(guardian, skills, agents, ident, ["first", "second"], True, lambda _: None)
    result = store.get(guardian, ident)
    assert result["attempts_used"] == 1
    assert result["tasks"][1]["state"] == "pending"


def test_recovery_receipts_invalidate_on_restart_and_guardian_stop(setup):
    store, guardian, skills = setup
    ident = project(setup, [task("first"), task("other")])
    store.transition(guardian, ident, "approve", True, skills)
    store.finish(guardian, ident, "first", "Registrado", True)
    store.transition(guardian, ident, "pause", True)
    review = store.get(guardian, ident)["recovery"]
    assert review["completed"] == ["first"]
    reopened = ProjectStore(store.path)
    with pytest.raises(ValueError):
        reopened.transition(guardian, ident, "resume", True, skills, review["resume"])
    with pytest.raises(ValueError, match="checkpoint"):
        reopened.transition(guardian, ident, "resume", True, skills, "ç" * 64)
    reopened_receipt = reopened.get(guardian, ident)["recovery"]["resume"]
    guardian.set_stopped(True)
    guardian.set_stopped(False)
    with pytest.raises(ValueError):
        reopened.transition(guardian, ident, "resume", True, skills, reopened_receipt)
    fresh = reopened.get(guardian, ident)["recovery"]
    assert fresh["state_sha256"] == review["state_sha256"]
    resumed = reopened.transition(guardian, ident, "resume", True, skills, fresh["resume"])
    assert resumed["completed"] == 1 and resumed["attempts_used"] == 0
    with pytest.raises(ValueError):
        reopened.transition(guardian, ident, "resume", True, skills, fresh["resume"])


def test_second_store_does_not_interrupt_live_project(setup, monkeypatch):
    owner, guardian, skills = setup
    ident = project(setup, [skill_task()])
    owner.transition(guardian, ident, "approve", True, skills)
    original = skills.run
    def observe(*args, **kwargs):
        peer = ProjectStore(owner.path)
        live = peer.get(guardian, ident)
        assert live["state"] == "active" and live["tasks"][0]["state"] == "running"
        with pytest.raises(ValueError, match="busy"):
            peer.run(guardian, skills, ident, "execute", True, lambda _: None)
        return original(*args, **kwargs)
    monkeypatch.setattr(skills, "run", observe)
    result = owner.run(guardian, skills, ident, "execute", True, lambda _: None)
    assert result["attempts_used"] == 1 and result["tasks"][0]["state"] == "awaiting_review"


def _hold_project_lease(path, ready):
    from time import sleep
    from nexus.project_activity import project_activity
    with ready, project_activity(path) as acquired:
        if not acquired:
            raise RuntimeError("Lease unavailable")
        ready.send(True)
        # No shared Event/Condition: terminating the child must not leave
        # the parent blocked on a semaphore during test cleanup.
        sleep(60)


def test_live_peer_recovers_abandoned_claim_without_running(setup):
    import multiprocessing
    from nexus.project_activity import project_activity
    owner, guardian, skills = setup
    ident = project(setup, [skill_task()])
    owner.transition(guardian, ident, "approve", True, skills)
    ctx = multiprocessing.get_context("spawn")
    ready, sender = ctx.Pipe(duplex=False)
    worker = ctx.Process(target=_hold_project_lease, args=(owner.path, sender))
    worker.start()
    sender.close()
    try:
        assert ready.poll(10), "Child did not acquire project lease"
        assert ready.recv() is True
        with sqlite3.connect(owner.path) as db:
            db.execute("UPDATE strategic_tasks SET state='running',claim='abandoned',attempts=1 WHERE project_id=? AND key='execute'", (ident,))
        peer = ProjectStore(owner.path)
        assert peer.get(guardian, ident)["tasks"][0]["state"] == "running"
        with pytest.raises(ValueError, match="busy"):
            peer.run(guardian, skills, ident, "execute", True, lambda _: None)
        worker.terminate()
        worker.join(10)
        assert not worker.is_alive()
        assert worker.exitcode is not None and worker.exitcode != 0
        with project_activity(owner.path) as acquired:
            assert acquired
        with pytest.raises(ValueError, match="recovered"):
            peer.run(guardian, skills, ident, "execute", True, lambda _: None)
        recovered = peer.get(guardian, ident)
        assert recovered["state"] == "paused"
        assert recovered["tasks"][0]["state"] == "interrupted"
        assert recovered["attempts_used"] == 1
        assert recovered["recovery"]["retry"]["execute"]
    finally:
        ready.close()
        if worker.is_alive():
            worker.terminate()
        worker.join(5)
        if worker.is_alive():
            worker.kill()
            worker.join(5)
        assert not worker.is_alive(), "Child process survived cleanup"
        worker.close()


def test_project_lease_alias_and_unsafe_files(tmp_path):
    import os
    from nexus.project_activity import project_activity
    if os.name != "posix":
        pytest.skip("POSIX lock ownership and symlink semantics")
    path = tmp_path / "nexus.db"
    path.touch()
    alias = tmp_path / "alias.db"
    alias.symlink_to(path)
    lease = tmp_path / "nexus.db.project-activity"
    with project_activity(path) as acquired:
        assert acquired
        with project_activity(alias) as second:
            assert not second
    lease.chmod(0o644)
    with pytest.raises(PermissionError):
        with project_activity(path):
            pytest.fail("Unsafe mode accepted")
    lease.unlink()
    lease.symlink_to(path)
    with pytest.raises(OSError):
        with project_activity(path):
            pytest.fail("Symlink accepted")
    lease.unlink()
    os.link(path, lease)
    with pytest.raises(PermissionError):
        with project_activity(path):
            pytest.fail("Hard-linked lock accepted")
