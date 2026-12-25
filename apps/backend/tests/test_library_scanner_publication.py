import sqlite3
from dataclasses import replace
import pytest
from nexus.guardian import Policy,RuntimeGuardian
from nexus.library_catalog_guardian import _authorize
from nexus.library_quarantine_guardian import SCAN,STAGE,guarded_register,guarded_start_scan
from nexus.library_quarantine_store import initialize
from nexus.library_scanner_evidence_store import initialize_evidence
from nexus.library_scanner_contract import Evidence,Verdict
from nexus.library_scanner_publication import publish_evidence

@pytest.fixture
def setup(tmp_path):
    db=sqlite3.connect(":memory:")
    initialize(db)
    initialize_evidence(db)
    g=RuntimeGuardian(tmp_path/"guardian.sqlite",Policy(allowed=frozenset({SCAN,STAGE,"guardian.stop","guardian.resume"})))
    item=guarded_register(g,db,"a"*64,12,"fixture",cancelled=lambda:False)
    guarded_start_scan(g,db,item,0,cancelled=lambda:False)
    epoch=_authorize(g,(SCAN,))
    try:
        yield g,db,item,epoch
    finally:
        db.close()

E=Evidence(Verdict.CLEAN,"a"*64,12,"fixture","1","1","policy")

def publish(s,**changes):
    g,db,item,epoch=s
    args=dict(revision=1,evidence=E,epoch=epoch,policy_id="policy",cancelled=lambda:False)|changes
    return publish_evidence(g,db,item,**args)

def unchanged(s):
    db=s[1]
    assert db.execute("SELECT state,revision FROM quarantine_items").fetchone()==("scanning",1)
    assert db.execute("SELECT count(*) FROM quarantine_evidence").fetchone()==(0,)

@pytest.mark.parametrize("verdict,state",[(Verdict.CLEAN,"clean"),(Verdict.DETECTED,"detected"),(Verdict.ERROR,"inconclusive")])
def test_publish(setup,verdict,state):
    result=publish(setup,evidence=replace(E,verdict=verdict))
    assert result[0].value==state
    assert setup[1].execute("SELECT revision,verdict FROM quarantine_evidence").fetchone()==(2,verdict.value)

@pytest.mark.parametrize("resume",[False,True])
def test_revocation(setup,resume):
    setup[0].set_stopped(True)
    if resume:
        setup[0].set_stopped(False)
    with pytest.raises(PermissionError):
        publish(setup)
    unchanged(setup)

def test_cancel(setup):
    checks=iter([False,True])
    with pytest.raises(InterruptedError):
        publish(setup,cancelled=lambda:next(checks))
    unchanged(setup)

def test_wrong_digest(setup):
    with pytest.raises(ValueError):
        publish(setup,evidence=replace(E,sha256="b"*64))
    unchanged(setup)

def test_stale_revision(setup):
    with pytest.raises(RuntimeError):
        publish(setup,revision=0)
    unchanged(setup)

def test_insert_failure(setup):
    setup[1].execute("CREATE TRIGGER reject_evidence BEFORE INSERT ON quarantine_evidence BEGIN SELECT RAISE(ABORT,'reject'); END")
    with pytest.raises(sqlite3.IntegrityError):
        publish(setup)
    unchanged(setup)
