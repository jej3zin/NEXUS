import sqlite3
from uuid import uuid4
import pytest
from nexus.advanced_memory import AdvancedMemory
from nexus.guardian import Policy, RuntimeGuardian
from nexus.memory import MemoryStore

@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"memory.db"
    memory=MemoryStore(path)
    memory.initialize()
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset({"memory.read","memory.write","memory.delete","guardian.stop","guardian.resume"})))
    return memory,AdvancedMemory(path),guardian

def test_additive_classification(setup):
    memory,advanced,g=setup
    row=memory.add("Existing note")
    assert advanced.get(g,row["id"])["layer"]=="unclassified"
    value=advanced.classify(g,row["id"],"episodic",False,"2000-01-01",0,True)
    assert value["revision"]==1 and value["content"]==row["content"]
    assert advanced.review_candidates(g)[0]["id"]==row["id"]
    with pytest.raises(ValueError):
        advanced.classify(g,row["id"],"personal",False,None,0,True)
    assert AdvancedMemory(memory.path).get(g,row["id"])["revision"]==1

def test_pinned_and_learning_protection(setup):
    memory,advanced,g=setup
    a=memory.add("Decision","learning:example")
    b=memory.add("Pinned")
    advanced.classify(g,b["id"],"personal",True,None,0,True)
    for row,revision in [(a,0),(b,1)]:
        with pytest.raises(PermissionError):
            advanced.classify(g,row["id"],"archived",False,None,revision,True)

def test_archive_search_and_restore(setup):
    memory,advanced,g=setup
    a=memory.add("Unique needle")
    advanced.classify(g,a["id"],"archived",False,None,0,True)
    assert advanced.search(g,"needle")["items"]==[]
    assert advanced.search(g,"needle",include_archived=True)["items"][0]["id"]==a["id"]
    advanced.classify(g,a["id"],"semantic",False,None,1,True)
    assert advanced.search(g,"needle")["items"][0]["id"]==a["id"]

def test_graph_expansion_and_legacy_delete_cleanup(setup):
    memory,advanced,g=setup
    a=memory.add("Alpha concept")
    b=memory.add("Other context")
    advanced.classify(g,b["id"],"semantic",False,None,0,True)
    advanced.link(g,a["id"],b["id"],"relates","User reviewed",True)
    result=advanced.search(g,"alpha")["items"]
    assert [r["id"] for r in result]==[a["id"],b["id"]]
    assert result[1]["related"]
    assert memory.delete(b["id"])
    assert advanced.graph(g,a["id"])["edges"]==[]
    with sqlite3.connect(memory.path) as db:
        assert db.execute("SELECT count(*) FROM memory_metadata").fetchone()[0]==0

def test_duplicate_candidates_do_not_delete(setup):
    memory,advanced,g=setup
    a=memory.add("Identical")
    b=memory.add("Identical")
    assert set(advanced.duplicates(g)[0]["ids"])=={a["id"],b["id"]}
    assert len(memory.export())==2

@pytest.mark.parametrize("date",["2026-02-30","today","2026-1-1"])
def test_invalid_review_date(setup,date):
    memory,advanced,g=setup
    a=memory.add("Note")
    with pytest.raises(ValueError):
        advanced.classify(g,a["id"],"semantic",False,date,0,True)

def test_link_validation_and_confirmation(setup):
    memory,advanced,g=setup
    a=memory.add("A")
    b=memory.add("B")
    with pytest.raises(PermissionError):
        advanced.link(g,a["id"],b["id"],"relates","User",False)
    with pytest.raises(ValueError):
        advanced.link(g,a["id"],a["id"],"relates","User",True)
    with pytest.raises(KeyError):
        advanced.link(g,a["id"],str(uuid4()),"relates","User",True)
    advanced.link(g,a["id"],b["id"],"relates","User",True)
    with pytest.raises(ValueError):
        advanced.link(g,a["id"],b["id"],"relates","User",True)

def test_guardian_stop_and_read_required(setup):
    memory,advanced,g=setup
    a=memory.add("Note")
    denied=RuntimeGuardian(memory.path,Policy(allowed=frozenset({"memory.write"})))
    with pytest.raises(PermissionError):
        advanced.classify(denied,a["id"],"semantic",False,None,0,True)
    g.set_stopped(True)
    with pytest.raises(PermissionError):
        advanced.search(g,"Note")
