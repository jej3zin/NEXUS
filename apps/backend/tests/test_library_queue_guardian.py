import sqlite3
from dataclasses import replace
import pytest
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_catalog_guardian as gate
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus import library_catalog_queue as queue
from nexus.library_inventory import InventoryEntry
from nexus.library_hash import HashResult

A=InventoryEntry(b"a",3,1,2,3)
B=replace(A,path=b"b")
DIGEST="a"*64
ACTIONS={gate.SCAN,gate.HASH,gate.PUBLISH}

@pytest.fixture
def db(tmp_path):
    conn=sqlite3.connect(tmp_path/"catalog.db")
    catalog.initialize(conn)
    progress.initialize_progress(conn)
    queue.initialize_queue(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        progress.start_scan(conn,"A")
    yield conn
    conn.close()

def guardian(tmp_path, actions=ACTIONS):
    return RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset(actions|{"guardian.stop","guardian.resume"})))

def stage(g,db):
    gate.guarded_stage(g,db,"A",1,[A,B],cancelled=lambda:False)

def process(g,db,**kwargs):
    return gate.guarded_process_pending(g,db,"A","/mnt/library",1,
        cancelled=kwargs.pop("cancelled",lambda:False),max_bytes=6,**kwargs)

def test_resume(tmp_path,db,monkeypatch):
    g=guardian(tmp_path)
    stage(g,db)
    monkeypatch.setattr(gate,"verified_hash",lambda *a,**kw:HashResult("complete",DIGEST,3))
    assert process(g,db,limit=1)==1
    other=sqlite3.connect(db.execute("PRAGMA database_list").fetchone()[2])
    try:
        assert process(g,other)==1
        assert process(g,other)==0
        assert catalog.duplicate_candidates(other,DIGEST,3)==[("A",b"a"),("A",b"b")]
    finally:
        other.close()

@pytest.mark.parametrize("missing",[gate.SCAN,gate.PUBLISH])
def test_stage_denied(tmp_path,db,missing):
    with pytest.raises(PermissionError):
        stage(guardian(tmp_path,ACTIONS-{missing}),db)
    assert queue.pending_entries(db,"A",1)==()

def test_cancelled(tmp_path,db,monkeypatch):
    g=guardian(tmp_path)
    stage(g,db)
    monkeypatch.setattr(gate,"verified_hash",lambda *a,**kw:pytest.fail("Cancelled read"))
    with pytest.raises(PermissionError):
        process(g,db,cancelled=lambda:True)
    assert queue.pending_entries(db,"A",1)==(A,B)

@pytest.mark.parametrize("resume",[False,True])
def test_revoked(tmp_path,db,monkeypatch,resume):
    g=guardian(tmp_path)
    stage(g,db)
    def revoke(*a,**kw):
        g.set_stopped(True)
        if resume:
            g.set_stopped(False)
        return HashResult("complete",DIGEST,3)
    monkeypatch.setattr(gate,"verified_hash",revoke)
    with pytest.raises(PermissionError):
        process(g,db)
    assert queue.pending_entries(db,"A",1)==(A,B)
    assert catalog.duplicate_candidates(db,DIGEST,3)==[]

def test_hash_failure(tmp_path,db,monkeypatch):
    g=guardian(tmp_path)
    stage(g,db)
    monkeypatch.setattr(gate,"verified_hash",lambda *a,**kw:HashResult("changed"))
    with pytest.raises(RuntimeError):
        process(g,db)
    assert queue.pending_entries(db,"A",1)==(A,B)
