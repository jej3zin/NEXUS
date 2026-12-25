import os
import sqlite3
import pytest
from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects, guarded_stage_copy
from nexus.library_quarantine_guardian import STAGE
from nexus.library_quarantine_recovery import AUDIT,reconcile

@pytest.fixture
def setup(tmp_path):
    root=tmp_path/"isolated"
    root.mkdir(mode=0o700)
    source=tmp_path/"source"
    source.write_bytes(b"fixture")
    db=sqlite3.connect(":memory:")
    initialize(db)
    initialize_objects(db)
    g=RuntimeGuardian(tmp_path/"guardian.sqlite",Policy(allowed=frozenset({STAGE,AUDIT})))
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:
        with source.open("rb") as f:
            yield g,db,root,f.fileno(),fd
    finally:
        os.close(fd)
        db.close()

def stage(s):
    g,db,_,source,fd=s
    return guarded_stage_copy(g,db,source,fd,"fixture",max_bytes=1024,reserve_bytes=0,cancelled=lambda:False)

def audit(s,**kwargs):
    g,db,_,_,fd=s
    return reconcile(g,db,fd,cancelled=lambda:False,**kwargs)

def test_stage(setup):
    key=stage(setup)
    _,db,root,_,_=setup
    name=db.execute("SELECT object_name FROM quarantine_objects WHERE item_id=?",(key,)).fetchone()[0]
    assert (root/name).read_bytes()==b"fixture"
    assert db.execute("SELECT state FROM quarantine_items").fetchone()==("pending",)
    assert not any(audit(setup).values())

def test_orphan_after_database_failure(setup):
    _,db,root,_,_=setup
    db.execute("CREATE TRIGGER reject_object BEFORE INSERT ON quarantine_objects BEGIN SELECT RAISE(ABORT,'reject'); END")
    with pytest.raises(sqlite3.IntegrityError):
        stage(setup)
    assert db.execute("SELECT count(*) FROM quarantine_items").fetchone()==(0,)
    assert audit(setup)["orphan"]==[next(root.iterdir()).name]

def test_partial_and_missing(setup):
    stage(setup)
    _,db,root,_,_=setup
    name=db.execute("SELECT object_name FROM quarantine_objects").fetchone()[0]
    (root/name).unlink()
    partial=root/("."+"a"*32+".partial")
    partial.touch(mode=0o600)
    result=audit(setup)
    assert result["partial"]==[partial.name]
    assert result["not_observed"]==[name]
    assert partial.exists()

def test_symlink(setup):
    root=setup[2]
    (root/("a"*32)).symlink_to("/dev/null")
    assert audit(setup)["unexpected"]==["a"*32]

def test_limit(setup):
    root=setup[2]
    for name in ("a"*32,"b"*32):
        (root/name).touch(mode=0o600)
    with pytest.raises(RuntimeError):
        audit(setup,limit=1)

def test_denied(setup,tmp_path):
    _,db,root,source,fd=setup
    g=RuntimeGuardian(tmp_path/"denied.sqlite",Policy(allowed=frozenset()))
    with pytest.raises(PermissionError):
        stage((g,db,root,source,fd))
    assert not list(root.iterdir())
    with pytest.raises(PermissionError):
        audit((g,db,root,source,fd))
