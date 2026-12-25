import sqlite3
import pytest
from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_quarantine_store import initialize
from nexus import library_quarantine_guardian as q

@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as conn:
        initialize(conn)
        yield conn

def guardian(tmp_path,actions):
    return RuntimeGuardian(tmp_path/"guardian.sqlite",Policy(allowed=frozenset(set(actions)|{"guardian.stop","guardian.resume"})))

def stage(g,db,cancelled=lambda:False):
    return q.guarded_register(g,db,"a"*64,1,"fixture",cancelled=cancelled)

def count(db):
    return db.execute("SELECT count(*) FROM quarantine_items").fetchone()[0]

def test_allowed(tmp_path,db):
    g=guardian(tmp_path,{q.STAGE,q.SCAN,q.INVALIDATE})
    key=stage(g,db)
    assert q.guarded_start_scan(g,db,key,0,cancelled=lambda:False)[1]==1
    assert q.guarded_invalidate(g,db,key,1,cancelled=lambda:False)[1]==2
    assert any(r["action"]==q.STAGE and r["decision"]=="allow" for r in g.audit())

@pytest.mark.parametrize("stopped",[False,True])
def test_denied(tmp_path,db,stopped):
    g=guardian(tmp_path,{q.STAGE} if stopped else set())
    if stopped:
        g.set_stopped(True)
    with pytest.raises(PermissionError):
        stage(g,db)
    assert count(db)==0

def test_revoked(tmp_path,db,monkeypatch):
    g=guardian(tmp_path,{q.STAGE})
    require=g.require
    def revoke(action):
        require(action)
        g.set_stopped(True)
        g.set_stopped(False)
    monkeypatch.setattr(g,"require",revoke)
    with pytest.raises(PermissionError):
        stage(g,db)
    assert count(db)==0

@pytest.mark.parametrize("late",[False,True])
def test_cancelled(tmp_path,db,late):
    g=guardian(tmp_path,{q.STAGE})
    checks=iter([late is False,True])
    with pytest.raises(InterruptedError):
        stage(g,db,lambda:next(checks))
    assert count(db)==0

def test_scan_denied(tmp_path,db):
    g=guardian(tmp_path,{q.STAGE})
    key=stage(g,db)
    with pytest.raises(PermissionError):
        q.guarded_start_scan(g,db,key,0,cancelled=lambda:False)
    assert db.execute("SELECT state FROM quarantine_items").fetchone()==("pending",)
