import hashlib
import sqlite3
from contextlib import contextmanager
import os
import pytest
from nexus.guardian import Policy,RuntimeGuardian
from nexus import library_catalog_runtime as runtime
from nexus import library_directory_page as page
from nexus import library_verified_hash as verified
from nexus import library_catalog_finalize as finalize
from nexus import library_catalog_guardian as gate

@pytest.fixture
def env(tmp_path,monkeypatch):
    root=tmp_path/"volume"
    root.mkdir()
    @contextmanager
    def pin(*args):
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)
    for module in (runtime,page,verified,finalize):
        monkeypatch.setattr(module,"pin_volume",pin)
        if hasattr(module,"mount_id_matches"):
            monkeypatch.setattr(module,"mount_id_matches",lambda *a:True)
    db=sqlite3.connect(tmp_path/"catalog.db")
    runtime.initialize_runtime(db)
    g=RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset({gate.SCAN,gate.HASH,gate.PUBLISH})))
    yield root,db,g
    db.close()

def test_full_flow(env):
    root,db,g=env
    (root/"a").write_bytes(b"hello")
    (root/"sub").mkdir()
    (root/"sub"/"b").write_bytes(b"world")
    gen=runtime.begin_inventory(g,db,"A",str(root),cancelled=lambda:False)
    for _ in range(20):
        state=runtime.inventory_step(g,db,"A",str(root),gen,cancelled=lambda:False,max_bytes=100,page_limit=1)
        if state=="complete":
            break
    assert state=="complete"
    assert db.execute("SELECT relative_path,sha256 FROM catalog_locations ORDER BY relative_path").fetchall()==[
        (b"a",hashlib.sha256(b"hello").hexdigest()),
        (b"sub/b",hashlib.sha256(b"world").hexdigest())]

def test_existing_generation(env):
    root,db,g=env
    runtime.begin_inventory(g,db,"A",str(root),cancelled=lambda:False)
    with pytest.raises(RuntimeError):
        runtime.begin_inventory(g,db,"A",str(root),cancelled=lambda:False)

def test_cancelled_start(env):
    root,db,g=env
    with pytest.raises(PermissionError):
        runtime.begin_inventory(g,db,"A",str(root),cancelled=lambda:True)
    assert runtime.read_progress(db,"A") is None
