import sqlite3
import pytest
from nexus.guardian import RuntimeGuardian, Policy
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.skills import SkillStore
from nexus.projects import ProjectStore, validate_graph

ACTIONS={"projects.read","projects.propose","projects.review","projects.control","projects.run",
         "skills.propose","skills.evaluate","skills.review","skills.activate","skills.run","learning.read",
         "guardian.stop","guardian.resume"}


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
    store.transition(g,p,"approve",True)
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
    store.transition(g,p,"approve",True)
    def reject(_):
        raise RuntimeError("No RAM")
    with pytest.raises(RuntimeError):
        store.run(g,skills,p,"execute",True,reject)
    assert store.get(g,p)["tasks"][0]["attempts"]==0


def test_explicit_retry_budget(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True)
    skills.deactivate(g,"normalize",1,True)
    for attempt in (1,2):
        with pytest.raises(PermissionError):
            store.run(g,skills,p,"execute",True,lambda _:None)
        assert store.get(g,p)["tasks"][0]["attempts"]==attempt
        if attempt==1:
            with pytest.raises(PermissionError):
                store.reconcile(g,p,"execute",False)
            store.reconcile(g,p,"execute",True)
    with pytest.raises(ValueError):
        store.reconcile(g,p,"execute",True)


def test_recovery_requires_resume_and_retry(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True)
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE strategic_tasks SET state='running',attempts=1,claim='lost' WHERE project_id=?",(p,))
    reopened=ProjectStore(store.path)
    state=reopened.get(g,p)
    assert state["state"]=="paused" and state["tasks"][0]["state"]=="interrupted"
    with pytest.raises(ValueError):
        reopened.run(g,skills,p,"execute",True,lambda _:None)
    reopened.transition(g,p,"resume",True)
    with pytest.raises(ValueError):
        reopened.run(g,skills,p,"execute",True,lambda _:None)
    reopened.reconcile(g,p,"execute",True)
    assert reopened.run(g,skills,p,"execute",True,lambda _:None)["tasks"][0]["attempts"]==2


def test_pause_during_execution_discards_result(setup,monkeypatch):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True)
    real=skills.run
    def interrupted(*args,**kwargs):
        result=real(*args,**kwargs)
        store.transition(g,p,"pause",True)
        store.transition(g,p,"resume",True)
        store.reconcile(g,p,"execute",True)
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
    store.transition(g,p,"approve",True)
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
    store,g,_=setup
    p=project(setup,[task("first"),task("second",["first"])])
    store.transition(g,p,"approve",True)
    store.finish(g,p,"first","checked",True)
    state=store.transition(g,p,"cancel",True)
    assert state["state"]=="cancelled"
    assert [t["state"] for t in state["tasks"]]==["completed","cancelled"]
    with pytest.raises(ValueError):
        store.transition(g,p,"resume",True)


def test_guardian_denial(setup):
    store,g,skills=setup
    p=project(setup,[skill_task()])
    store.transition(g,p,"approve",True)
    g.set_stopped(True)
    with pytest.raises(PermissionError):
        store.run(g,skills,p,"execute",True,lambda _:None)
    g.set_stopped(False)
    assert store.get(g,p)["tasks"][0]["attempts"]==0
