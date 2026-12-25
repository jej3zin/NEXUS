from contextlib import contextmanager
import os
import pytest
from nexus import library_directory_scan as scanner

@pytest.fixture
def root(tmp_path,monkeypatch):
    path=tmp_path/"volume"
    path.mkdir()
    @contextmanager
    def pin(*args):
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)
    monkeypatch.setattr(scanner,"pin_volume",pin)
    monkeypatch.setattr(scanner,"mount_id_matches",lambda *a:True)
    return path

def run(root,path=b"",**kwargs):
    return scanner.scan_directory("A",str(root),path,cancelled=kwargs.pop("cancelled",lambda:False),**kwargs)

def test_inventory(root):
    (root/"file").write_bytes(b"abc")
    (root/"sub").mkdir()
    (root/"sub"/"nested").write_bytes(b"x")
    result=run(root)
    assert result.complete
    assert [(e.path,e.size) for e in result.entries]==[(b"file",3)]
    assert result.children==(b"sub",)
    assert run(root,b"sub").entries[0].path==b"sub/nested"

def test_symlink_and_fifo(root,tmp_path):
    outside=tmp_path/"outside"
    outside.mkdir()
    (outside/"secret").write_bytes(b"secret")
    (root/"link").symlink_to(outside,target_is_directory=True)
    os.mkfifo(root/"fifo")
    result=run(root)
    assert result.complete
    assert result.entries==result.children==()
    assert not run(root,b"link").complete

def test_non_utf8(root):
    fd=os.open(os.fsencode(root)+b"/\xff",os.O_CREAT|os.O_WRONLY,0o600)
    os.close(fd)
    assert run(root).entries[0].path==b"\xff"

def test_limit(root):
    (root/"a").touch()
    (root/"b").touch()
    result=run(root,max_entries=1)
    assert not result.complete and result.reason=="entry_limit"
    assert result.entries==result.children==()

def test_exact_limit(root):
    (root/"a").touch()
    assert run(root,max_entries=1).complete

def test_cancel(root):
    assert not run(root,cancelled=lambda:True).complete

def test_mount_change(root,monkeypatch):
    monkeypatch.setattr(scanner,"mount_id_matches",lambda *a:False)
    assert not run(root).complete

def test_nested_mount_identity(root,monkeypatch):
    (root/"file").touch()
    original=scanner._mount_id
    monkeypatch.setattr(scanner,"_mount_id",lambda fd:original(fd)+(1 if os.path.isfile(f"/proc/self/fd/{fd}") else 0))
    assert run(root).reason=="foreign_mount"

@pytest.mark.parametrize("path",[b"../outside",b"/absolute",b"a//b"])
def test_invalid_path(root,path):
    with pytest.raises(ValueError):
        run(root,path)
