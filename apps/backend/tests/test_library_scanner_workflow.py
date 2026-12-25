import os
import sqlite3
import pytest
from nexus.guardian import Policy,RuntimeGuardian
from nexus.library_quarantine_guardian import STAGE,SCAN
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects,guarded_stage_copy
from nexus.library_scanner_evidence_store import initialize_evidence
from nexus.library_scanner_contract import Evidence,Verdict
from nexus.library_scanner_workflow import run_scan,recover_interrupted_scan

@pytest.fixture
def setup(tmp_path):
    root=tmp_path/"private"
    root.mkdir(mode=0o700)
    source=tmp_path/"source"
    source.write_bytes(b"fixture")
    db=sqlite3.connect(":memory:")
    initialize(db)
    initialize_objects(db)
    initialize_evidence(db)
    g=RuntimeGuardian(tmp_path/"guardian.sqlite",Policy(allowed=frozenset({STAGE,SCAN,"guardian.stop","guardian.resume"})))
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:
        with source.open("rb") as f:
            item=guarded_stage_copy(g,db,f.fileno(),fd,"fixture",max_bytes=1024,reserve_bytes=0,cancelled=lambda:False)
        yield g,db,fd,item,root
    finally:
        os.close(fd)
        db.close()

def scanner(fd,*,sha256,size,policy_id,cancelled):
    assert os.pread(fd,size,0)==b"fixture"
    return Evidence(Verdict.CLEAN,sha256,size,"fixture","1","1",policy_id)

def run(s,adapter=scanner):
    g,db,fd,item,_=s
    return run_scan(g,db,fd,item,0,scanner=adapter,policy_id="fixture",max_bytes=1024,cancelled=lambda:False)

def state(s):
    return s[1].execute("SELECT state,revision FROM quarantine_items").fetchone()

def test_success(setup):
    assert run(setup)[0].value=="clean"
    assert state(setup)==("clean",2)

def test_mutation(setup):
    def mutate(fd,**kwargs):
        evidence=scanner(fd,**kwargs)
        next(setup[4].iterdir()).write_bytes(b"changed")
        return evidence
    with pytest.raises((RuntimeError,PermissionError)):
        run(setup,mutate)
    assert state(setup)==("scanning",1)

def test_recovery(setup, monkeypatch, tmp_path):
    def fail(*args,**kwargs):
        raise InterruptedError("fixture interruption")
    with pytest.raises(InterruptedError):
        run(setup,fail)
    g,db,fd,item,_=setup
    from nexus import library_scanner_workflow
    from nexus.library_scanner_admission import admission
    runtime=tmp_path/"runtime"
    runtime.mkdir(mode=0o700)
    monkeypatch.setattr(library_scanner_workflow,"admission",lambda:admission(runtime))
    recover_interrupted_scan(g,db,item,1,directory_fd=fd,cancelled=lambda:False)
    assert state(setup)==("inconclusive",2)

def test_revoked(setup):
    def revoke(fd,**kwargs):
        evidence=scanner(fd,**kwargs)
        setup[0].set_stopped(True)
        setup[0].set_stopped(False)
        return evidence
    with pytest.raises((PermissionError,RuntimeError,InterruptedError)):
        run(setup,revoke)
    assert state(setup)==("scanning",1)
    assert setup[1].execute("SELECT count(*) FROM quarantine_evidence").fetchone()==(0,)


def test_candidate_uses_guardian_workflow(setup, monkeypatch):
    from nexus import library_scanner_executor
    from nexus.library_scanner_workflow import run_candidate_scan
    g, db, fd, item, _ = setup

    def candidate(snapshot, *, sha256, size, policy_id, cancelled):
        assert os.pread(snapshot, size, 0) == b"fixture"
        return Evidence(Verdict.SUSPICIOUS, sha256, size, "clamav", "1.5.5", "unverified", policy_id)

    monkeypatch.setattr(library_scanner_executor, "execute_candidate", candidate)
    result = run_candidate_scan(g, db, fd, item, 0, policy_id="fixture",
                                max_bytes=1024, cancelled=lambda: False)
    assert result[0].value == "suspicious"


def test_candidate_does_not_launch_after_stop(setup, monkeypatch):
    from nexus import library_scanner_executor
    from nexus.library_scanner_workflow import run_candidate_scan
    g, db, fd, item, _ = setup
    monkeypatch.setattr(library_scanner_executor, "execute_candidate",
                        lambda *a, **kw: pytest.fail("Revoked scanner started"))
    g.set_stopped(True)
    with pytest.raises(PermissionError):
        run_candidate_scan(g, db, fd, item, 0, policy_id="fixture",
                           max_bytes=1024, cancelled=lambda: False)
