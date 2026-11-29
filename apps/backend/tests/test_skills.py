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


@pytest.mark.parametrize("kind",["text.lower","text.upper","text.words"])
def test_extended_operation_fixtures(kind):
    assert evaluate(kind)["passed"] == 6


def test_composition_and_version_pin(setup):
    skills,g,learning,memory = setup
    source = approved_learning(learning)
    dependency = approved(setup,"text.lower","lower")
    skills.activate(g,"lower",dependency,True)
    args = (g,learning,"combined","Normalize after lowercase","text.normalize",source["id"])
    recipe = [{"slug":"lower","version":dependency}]
    cases = [{"text":"  HELLO   WORLD ","expected":{"text":"hello world"}}]
    created = skills.propose(*args,dependencies=recipe,fixtures=cases)
    assert created["dependencies"] == recipe
    evaluated = skills.validate(g,"combined",1)
    assert evaluated["evaluation"]["passed"] == 7
    skills.review(g,"combined",1,"approved","Checked",True)
    skills.activate(g,"combined",1,True)
    assert skills.run(g,"combined",1,"  TEST   DATA ")["output"] == {"text":"test data"}
    assert {x["slug"] for x in dispatch("skill_list",{},memory,g,skills)} == {"lower","combined"}
    newer = approved(setup,"text.upper","lower")
    skills.activate(g,"lower",newer,True)
    with pytest.raises(PermissionError):
        skills.run(g,"combined",1,"hello")
    assert "combined" not in {x["slug"] for x in skills.discover(g)}
    assert not next(x for x in skills.list(g) if x["slug"]=="combined")["dependencies_ready"]
    skills.activate(g,"lower",dependency,True)
    assert skills.run(g,"combined",1,"  TEST   DATA ")["output"] == {"text":"test data"}


def test_recipe_comparison_and_failed_evaluation(setup):
    skills,g,learning,_ = setup
    old = approved(setup,"text.normalize","sample")
    source = approved_learning(learning)
    fixtures = [{"text":"NEXUS","expected":{"text":"nexus"}}]
    candidate = skills.propose(g,learning,"sample","Lower","text.lower",source["id"],fixtures=fixtures)
    report = skills.compare(g,"sample",candidate["version"],old)
    assert report["candidate"]["passed"] == 1 and report["baseline"]["passed"] == 0
    failed = skills.propose(g,learning,"sample","Wrong","text.upper",source["id"],fixtures=fixtures)
    result = skills.validate(g,"sample",failed["version"])
    assert result["state"] == "draft" and result["evaluation"]["passed"] == 6
    with pytest.raises(ValueError):
        skills.review(g,"sample",failed["version"],"approved","No",True)


def test_recipe_invalid_dependencies(setup):
    skills,g,learning,_ = setup
    source = approved_learning(learning)
    approved(setup,"text.lower","lower")
    args = (g,learning,"lower","Invalid","text.normalize",source["id"])
    fixtures = [{"text":"NEXUS","expected":{"text":"nexus"}}]
    with pytest.raises(ValueError):
        skills.propose(*args,dependencies=[{"slug":"lower","version":1}],fixtures=fixtures)
    with pytest.raises(ValueError):
        skills.propose(g,learning,"other","No fixtures","text.normalize",source["id"],
                       dependencies=[{"slug":"lower","version":1}])
    with pytest.raises(ValueError):
        skills.propose(g,learning,"other","Duplicate","text.normalize",source["id"],
                       dependencies=[{"slug":"lower","version":1}]*2,fixtures=fixtures)


def test_revocation_during_execution(setup,monkeypatch):
    from nexus import skills as module
    skills,g,_,_ = setup
    approved(setup)
    skills.activate(g,"sample",1,True)
    original = module.operation
    def revoked(*args):
        result = original(*args)
        g.set_stopped(True)
        g.set_stopped(False)
        return result
    monkeypatch.setattr(module,"operation",revoked)
    with pytest.raises(PermissionError):
        skills.run(g,"sample",1,"test")
    assert skills.audit(g)[0]["action"] == "activated"


def test_deactivation_reactivation_during_execution(setup,monkeypatch):
    from nexus import skills as module
    skills,g,_,_ = setup
    approved(setup)
    skills.activate(g,"sample",1,True)
    original = module.operation
    def changed(*args):
        result = original(*args)
        skills.deactivate(g,"sample",1,True)
        skills.activate(g,"sample",1,True)
        return result
    monkeypatch.setattr(module,"operation",changed)
    with pytest.raises(PermissionError):
        skills.run(g,"sample",1,"test")
    assert skills.audit(g)[0]["action"] == "activated"
