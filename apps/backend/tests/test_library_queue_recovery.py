from contextlib import contextmanager
import sqlite3
import pytest
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus import library_catalog_queue as queue
from nexus import library_queue_recovery as recovery
from nexus.library_inventory import InventoryEntry

ENTRY=InventoryEntry(b"file",3,1,2,3)
ACTIONS={recovery.SCAN,recovery.HASH,recovery.PUBLISH}

@pytest.fixture
def db():
    conn=sqlite3.connect(":memory:")
    catalog.initialize(conn)
    progress.initialize_progress(conn)
    queue.initialize_queue(conn)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        progress.start_scan(conn,"A")
        queue.stage_entries(conn,"A",1,[ENTRY])
    yield conn
    conn.close()

def guardian(tmp_path,actions=ACTIONS):
    return RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset(actions|{"guardian.stop","guardian.resume"})))

def close(db,status):
    with db:
        db.execute("BEGIN IMMEDIATE")
        progress.checkpoint(db,"A",1,status=status)

@contextmanager
def pin(*args):
    yield 1

def run(g,db,**kwargs):
    return recovery.recover_queue(g,db,"A","/mnt/library",kwargs.pop("generation",1),
        cancelled=kwargs.pop("cancelled",lambda:False))

@pytest.mark.parametrize("status",["interrupted","disconnected"])
def test_recovery(tmp_path,db,monkeypatch,status):
    close(db,status)
    monkeypatch.setattr(recovery,"pin_volume",pin)
    assert run(guardian(tmp_path),db)==1
    assert progress.read_progress(db,"A")== (1,"running",0)
    assert queue.pending_entries(db,"A",1)==(ENTRY,)

@pytest.mark.parametrize("status",["running","complete"])
def test_not_recoverable(tmp_path,db,monkeypatch,status):
    if status!="running":
        close(db,status)
    monkeypatch.setattr(recovery,"pin_volume",pin)
    with pytest.raises(RuntimeError):
        run(guardian(tmp_path),db)
    assert progress.read_progress(db,"A")[1]==status

def test_wrong_generation(tmp_path,db,monkeypatch):
    close(db,"interrupted")
    monkeypatch.setattr(recovery,"pin_volume",pin)
    with pytest.raises(RuntimeError):
        run(guardian(tmp_path),db,generation=2)

def test_disconnected(tmp_path,db,monkeypatch):
    close(db,"disconnected")
    @contextmanager
    def unavailable(*args):
        raise OSError("Unavailable")
        yield
    monkeypatch.setattr(recovery,"pin_volume",unavailable)
    with pytest.raises(OSError):
        run(guardian(tmp_path),db)
    assert progress.read_progress(db,"A")[1]=="disconnected"

def test_denied(tmp_path,db,monkeypatch):
    close(db,"interrupted")
    monkeypatch.setattr(recovery,"pin_volume",lambda *a:pytest.fail("Unauthorized probe"))
    with pytest.raises(PermissionError):
        run(guardian(tmp_path,ACTIONS-{recovery.HASH}),db)

def test_revoked(tmp_path,db,monkeypatch):
    close(db,"interrupted")
    g=guardian(tmp_path)
    @contextmanager
    def revoke(*args):
        g.set_stopped(True)
        g.set_stopped(False)
        yield 1
    monkeypatch.setattr(recovery,"pin_volume",revoke)
    with pytest.raises(PermissionError):
        run(g,db)
    assert progress.read_progress(db,"A")[1]=="interrupted"

def test_cancelled(tmp_path,db,monkeypatch):
    close(db,"interrupted")
    monkeypatch.setattr(recovery,"pin_volume",lambda *a:pytest.fail("Cancelled probe"))
    with pytest.raises(PermissionError):
        run(guardian(tmp_path),db,cancelled=lambda:True)
