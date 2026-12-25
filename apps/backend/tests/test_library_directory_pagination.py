import sqlite3
from contextlib import contextmanager
import os
import pytest
from nexus.guardian import Policy,RuntimeGuardian
from nexus import library_catalog as catalog
from nexus import library_catalog_progress as progress
from nexus import library_catalog_queue as queue
from nexus import library_directory_queue as frontier
from nexus import library_directory_cursor_store as store
from nexus import library_directory_page as reader
from nexus import library_directory_page_worker as worker
from nexus.library_directory_cursor import DirectoryCursor,select_page

@pytest.fixture
def setup(tmp_path,monkeypatch):
    root=tmp_path/"volume"
    root.mkdir()
    @contextmanager
    def pin(*args):
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)
    monkeypatch.setattr(reader,"pin_volume",pin)
    monkeypatch.setattr(reader,"mount_id_matches",lambda *a:True)
    db=sqlite3.connect(tmp_path/"catalog.db")
    catalog.initialize(db)
    progress.initialize_progress(db)
    queue.initialize_queue(db)
    frontier.initialize_frontier(db)
    store.initialize_cursors(db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        progress.start_scan(db,"A")
        frontier.seed_frontier(db,"A",1)
    g=RuntimeGuardian(tmp_path/"guardian.db",Policy(allowed=frozenset({worker.SCAN,worker.PUBLISH})))
    yield root,db,g
    db.close()

def run(root,db,g,**kwargs):
    return worker.process_page(g,db,"A",str(root),1,cancelled=kwargs.pop("cancelled",lambda:False),limit=2,**kwargs)

def test_large_selection():
    identity=(1,2,3,4,5)
    names=(str(i).zfill(6).encode() for i in reversed(range(10001)))
    page,cursor=select_page(names,identity,DirectoryCursor(identity),limit=256,cancelled=lambda:False)
    assert len(page)==256 and page[0]==b"000000" and cursor.after==b"000255"

def test_restart(setup):
    root,db,g=setup
    for name in ("e","c","a","b","d"):
        (root/name).touch()
    assert run(root,db,g).cursor.after==b"b"
    other=sqlite3.connect(db.execute("PRAGMA database_list").fetchone()[2])
    try:
        assert run(root,other,g).cursor.after==b"d"
        assert run(root,other,g).cursor is None
        assert run(root,other,g) is None
        assert [e.path for e in queue.pending_entries(other,"A",1)]==[b"a",b"b",b"c",b"d",b"e"]
    finally:
        other.close()

def test_mutation(setup):
    root,db,g=setup
    for name in ("a","b","c"):
        (root/name).touch()
    run(root,db,g)
    before=store.read_cursor(db,"A",1,b"")
    (root/"d").touch()
    with pytest.raises(ValueError):
        run(root,db,g)
    assert store.read_cursor(db,"A",1,b"")==before

def test_children(setup):
    root,db,g=setup
    (root/"a").mkdir()
    (root/"b").touch()
    (root/"c").mkdir()
    run(root,db,g)
    assert frontier.next_directory(db,"A",1)==b""
    run(root,db,g)
    assert frontier.next_directory(db,"A",1)==b"a"
    run(root,db,g)
    assert frontier.next_directory(db,"A",1)==b"c"

def test_rollback(setup,monkeypatch):
    root,db,g=setup
    for name in ("a","b","c"):
        (root/name).touch()
    def fail(*args):
        raise RuntimeError("Injected failure")
    monkeypatch.setattr(worker,"save_cursor",fail)
    with pytest.raises(RuntimeError):
        run(root,db,g)
    assert queue.pending_entries(db,"A",1)==()
    assert store.read_cursor(db,"A",1,b"") is None

def test_cancel(setup):
    root,db,g=setup
    with pytest.raises(PermissionError):
        run(root,db,g,cancelled=lambda:True)
    assert frontier.next_directory(db,"A",1)==b""
