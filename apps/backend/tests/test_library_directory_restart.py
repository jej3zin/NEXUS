from contextlib import nullcontext
import pytest
from test_library_directory_pagination import setup,run
from nexus import library_directory_restart as restart
from nexus import library_catalog_progress as progress
from nexus import library_directory_queue as frontier
from nexus import library_directory_cursor_store as store

def test_restart(setup,monkeypatch):
    root,db,g=setup
    for name in ("a","b","c"):
        (root/name).touch()
    run(root,db,g)
    monkeypatch.setattr(restart,"pin_volume",lambda *a:nullcontext())
    assert restart.restart_inventory(g,db,"A",str(root),1,cancelled=lambda:False)==2
    assert progress.read_progress(db,"A")== (2,"running",0)
    assert frontier.next_directory(db,"A",2)==b""
    assert store.read_cursor(db,"A",2,b"") is None
    with pytest.raises(RuntimeError):
        run(root,db,g)

def test_cancel(setup,monkeypatch):
    root,db,g=setup
    monkeypatch.setattr(restart,"pin_volume",lambda *a:pytest.fail("Unexpected pin"))
    with pytest.raises(PermissionError):
        restart.restart_inventory(g,db,"A",str(root),1,cancelled=lambda:True)
    assert progress.read_progress(db,"A")== (1,"running",0)

def test_rollback(setup,monkeypatch):
    root,db,g=setup
    monkeypatch.setattr(restart,"pin_volume",lambda *a:nullcontext())
    def fail(*args):
        raise RuntimeError("Injected failure")
    monkeypatch.setattr(restart,"seed_frontier",fail)
    with pytest.raises(RuntimeError):
        restart.restart_inventory(g,db,"A",str(root),1,cancelled=lambda:False)
    assert progress.read_progress(db,"A")== (1,"running",0)
    assert frontier.next_directory(db,"A",1)==b""
