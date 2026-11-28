import hashlib
import sqlite3
import pytest

from nexus.guardian import RuntimeGuardian, Policy
from nexus.learning import LearningStore
from nexus.memory import MemoryStore
from nexus.skills import SkillStore, evaluate
from nexus.agent_tools import dispatch

ACTIONS = {"skills.read","skills.propose","skills.evaluate","skills.review","skills.activate",
           "skills.run","learning.read","memory.read","guardian.stop","guardian.resume","agents.run"}


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "nexus.db"
    sqlite3.connect(path).close()
    memory = MemoryStore(path)
    memory.initialize()
    learning = LearningStore(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset(ACTIONS)))
    skills = SkillStore(path)
    return skills, guardian, learning, memory


def approved_learning(learning):
    item = learning.propose("feedback", "Reviewed workflow", "user", 0.5)
    return learning.review(item["id"], "approved", "Checked")


def proposal(setup, kind="text.normalize", slug="sample"):
    skills, guardian, learning, _ = setup
    source = approved_learning(learning)
    return skills.propose(guardian, learning, slug, "Example skill", kind, source["id"])


def approved(setup, kind="text.normalize", slug="sample"):
    skills, guardian, _, _ = setup
    item = proposal(setup, kind, slug)
    version = item["version"]
    skills.validate(guardian, slug, version)
    skills.review(guardian, slug, version, "approved", "Reviewed fixtures", True)
    return version


def test_lifecycle_and_provenance(setup):
    skills, g, learning, _ = setup
    item = proposal(setup)
    assert item["state"] == "draft" and not item["active"]
    assert item["source_digest"] == hashlib.sha256(learning.get(item["learning_id"])["content"].encode()).hexdigest()
    with pytest.raises(PermissionError):
        skills.run(g, "sample", 1, "hello")
    with pytest.raises(ValueError):
        skills.activate(g, "sample", 1, True)
    with pytest.raises(ValueError):
        skills.review(g, "sample", 1, "approved", "note", True)
    report = skills.validate(g, "sample", 1)
    assert report["evaluation"]["passed"] == report["evaluation"]["total"] == 6
    with pytest.raises(PermissionError):
        skills.review(g, "sample", 1, "approved", "note", False)
    skills.review(g, "sample", 1, "approved", "note", True)
    with pytest.raises(PermissionError):
        skills.run(g, "sample", 1, "hello")
    with pytest.raises(PermissionError):
        skills.activate(g, "sample", 1, False)
    skills.activate(g, "sample", 1, True)
    assert skills.run(g, "sample", 1, "  hello   world ")["output"] == {"text":"hello world"}
    assert [e["action"] for e in skills.audit(g)] == ["executed","activated","approved","validated","proposed"]


def test_version_replacement_and_rollback(setup):
    skills, g, _, _ = setup
    v1 = approved(setup)
    v2 = approved(setup)
    assert (v1,v2) == (1,2)
    skills.activate(g,"sample",1,True)
    skills.activate(g,"sample",2,True)
    with pytest.raises(PermissionError):
        skills.run(g,"sample",1,"hello")
    reopened = SkillStore(skills.path)
    assert [v["version"] for v in reopened.list(g) if v["active"]] == [2]
    reopened.activate(g,"sample",1,True)
    assert reopened.run(g,"sample",1,"hello")["output"] == {"text":"hello"}
    reopened.deactivate(g,"sample",1,True)
    assert not any(v["active"] for v in reopened.list(g))


def test_rejection_is_terminal(setup):
    skills,g,_,_ = setup
    proposal(setup)
    skills.validate(g,"sample",1)
    skills.review(g,"sample",1,"rejected","No",True)
    with pytest.raises(ValueError):
        skills.activate(g,"sample",1,True)
    with pytest.raises(ValueError):
        skills.review(g,"sample",1,"approved","Retry",True)


def test_learning_must_be_approved(setup):
    skills,g,learning,_ = setup
    source = learning.propose("feedback","Pending","user",0.5)
    with pytest.raises(ValueError):
        skills.propose(g,learning,"sample","Example","text.normalize",source["id"])


@pytest.mark.parametrize("kind",["shell","network.external","__import__"])
def test_unknown_operation_denied(setup,kind):
    skills,g,learning,_ = setup
    source = approved_learning(learning)
    with pytest.raises(ValueError):
        skills.propose(g,learning,"sample","Example",kind,source["id"])


def test_memory_capability_checked_every_use(setup):
    skills,g,_,memory = setup
    for i in range(8):
        memory.add("sample " + str(i))
    version = approved(setup,"memory.count")
    skills.activate(g,"sample",version,True)
    assert skills.run(g,"sample",version,"sample")["output"] == {"matches_up_to_five":5}
    denied = RuntimeGuardian(skills.path,Policy(allowed=frozenset(ACTIONS-{"memory.read"})))
    with pytest.raises(PermissionError):
        skills.run(denied,"sample",version,"sample")


def test_stop_and_agent_boundary(setup):
    skills,g,_,memory = setup
    version = approved(setup)
    skills.activate(g,"sample",version,True)
    args = {"slug":"sample","version":version,"text":"hello"}
    assert dispatch("skill_run",args,memory,g,skills)["output"] == {"text":"hello"}
    with pytest.raises(ValueError):
        dispatch("skill_activate",args,memory,g,skills)
    with pytest.raises(ValueError):
        dispatch("skill_run",dict(args,confirmed=True),memory,g,skills)
    g.set_stopped(True)
    with pytest.raises(PermissionError):
        skills.run(g,"sample",version,"hello")


@pytest.mark.parametrize("value",[""," "*5,"a"*201,None])
def test_bad_input(setup,value):
    skills,g,_,_ = setup
    version = approved(setup)
    skills.activate(g,"sample",version,True)
    with pytest.raises(ValueError):
        skills.run(g,"sample",version,value)


def test_catalog_limit(setup,monkeypatch):
    from nexus import skills as module
    monkeypatch.setattr(module,"LIMIT",1)
    proposal(setup)
    with pytest.raises(ValueError,match="capacity"):
        proposal(setup)


def test_evaluation_fixtures():
    assert evaluate("text.normalize")["passed"] == 6
    assert evaluate("memory.count")["passed"] == 6
