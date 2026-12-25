from contextlib import contextmanager
import os
import pytest
from test_library_directory_pagination import setup,run
from nexus import library_catalog_finalize as finalize
from nexus import library_location_probe as probe
from nexus import library_catalog_progress as progress

def pin_for(root):
    @contextmanager
    def pin(*args):
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)
    return pin

def test_finalize(setup,monkeypatch):
    root,db,g=setup
    monkeypatch.setattr(finalize,"pin_volume",pin_for(root))
    monkeypatch.setattr(finalize,"mount_id_matches",lambda *a:True)
    with pytest.raises(RuntimeError):
        finalize.finalize_inventory(g,db,"A",str(root),1,cancelled=lambda:False)
    run(root,db,g)
    finalize.finalize_inventory(g,db,"A",str(root),1,cancelled=lambda:False)
    assert progress.read_progress(db,"A")[1]=="complete"

def test_pending_blocks(setup,monkeypatch):
    root,db,g=setup
    (root/"file").touch()
    run(root,db,g)
    monkeypatch.setattr(finalize,"pin_volume",pin_for(root))
    monkeypatch.setattr(finalize,"mount_id_matches",lambda *a:True)
    with pytest.raises(RuntimeError):
        finalize.finalize_inventory(g,db,"A",str(root),1,cancelled=lambda:False)
    assert progress.read_progress(db,"A")[1]=="running"

def test_probe(setup,monkeypatch):
    root,db,g=setup
    (root/"file").touch()
    (root/"link").symlink_to(root)
    monkeypatch.setattr(probe,"pin_volume",pin_for(root))
    monkeypatch.setattr(probe,"mount_id_matches",lambda *a:True)
    def check(path):
        return probe.probe_location(g,"A",str(root),path,cancelled=lambda:False)
    assert check(b"file")=="present"
    assert check(b"missing")=="not_observed"
    assert check(b"link")=="not_regular"
    assert check(b"link/file")=="blocked_path"

@pytest.mark.parametrize("path",[b"../file",b"/file",b"a//b",b"a\x00b"])
def test_invalid_path(setup,path):
    root,db,g=setup
    with pytest.raises(ValueError):
        probe.probe_location(g,"A",str(root),path,cancelled=lambda:False)
