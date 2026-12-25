import sqlite3
import pytest
from nexus.guardian import Policy,RuntimeGuardian
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus import library_catalog_queue as queue
from nexus import library_directory_queue as frontier
from nexus import library_directory_worker as worker
from nexus.library_directory_scan import DirectoryResult
from nexus.library_inventory import InventoryEntry

ENTRY=InventoryEntry(b"file",3,1,2,3)
ACTIONS={worker.SCAN,worker.PUBLISH}

@pytest.fixture
def db(tmp_path):
    conn=sqlite3.connect(tmp_path/"catalog.db")
    catalog.initialize(conn)
    progress.initialize_progress(conn)
    queue.initialize_queue(conn)
    frontier.initialize_frontier(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        progress.start_scan(conn,"A")
        frontier.seed_frontier(conn,"A",1)
    yield conn
    conn.close()

def guardian(tmp_path,actions=ACTIONS):
    return RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset(actions|{"guardian.stop","guardian.resume"})))

def run(g,db,**kwargs):
    return worker.process_directory(g,db,"A","/mnt/library",1,cancelled=kwargs.pop("cancelled",lambda:False),**kwargs)

def test_advance(tmp_path,db,monkeypatch):
    g=guardian(tmp_path)
    monkeypatch.setattr(worker,"scan_directory",lambda *a,**kw:DirectoryResult((ENTRY,),(b"sub",),True,None))
    assert run(g,db).complete
    assert queue.pending_entries(db,"A",1)==(ENTRY,)
    other=sqlite3.connect(db.execute("PRAGMA database_list").fetchone()[2])
    try:
        assert frontier.next_directory(other,"A",1)==b"sub"
    finally:
        other.close()

def test_incomplete(tmp_path,db,monkeypatch):
    monkeypatch.setattr(worker,"scan_directory",lambda *a,**kw:DirectoryResult((),(),False,"entry_limit"))
    assert not run(guardian(tmp_path),db).complete
    assert frontier.next_directory(db,"A",1)==b""
    assert queue.pending_entries(db,"A",1)==()

def test_rollback(tmp_path,db,monkeypatch):
    monkeypatch.setattr(worker,"scan_directory",lambda *a,**kw:DirectoryResult((ENTRY,),(b"../bad",),True,None))
    with pytest.raises(ValueError):
        run(guardian(tmp_path),db)
    assert frontier.next_directory(db,"A",1)==b""
    assert queue.pending_entries(db,"A",1)==()

@pytest.mark.parametrize("missing",sorted(ACTIONS))
def test_denied(tmp_path,db,monkeypatch,missing):
    monkeypatch.setattr(worker,"scan_directory",lambda *a,**kw:pytest.fail("Unauthorized scan"))
    with pytest.raises(PermissionError):
        run(guardian(tmp_path,ACTIONS-{missing}),db)

def test_revoked(tmp_path,db,monkeypatch):
    g=guardian(tmp_path)
    def revoke(*a,**kw):
        g.set_stopped(True)
        g.set_stopped(False)
        return DirectoryResult((ENTRY,),(),True,None)
    monkeypatch.setattr(worker,"scan_directory",revoke)
    with pytest.raises(PermissionError):
        run(g,db)
    assert frontier.next_directory(db,"A",1)==b""
    assert queue.pending_entries(db,"A",1)==()

def test_finished(tmp_path,db,monkeypatch):
    g=guardian(tmp_path)
    monkeypatch.setattr(worker,"scan_directory",lambda *a,**kw:DirectoryResult((),(),True,None))
    assert run(g,db).complete
    assert run(g,db) is None
