import os
import hashlib
from contextlib import nullcontext, contextmanager
import pytest
from nexus.library_quarantine_storage import stage_copy

@pytest.fixture
def fixture(tmp_path):
    source=tmp_path/"source"
    source.write_bytes(b"harmless fixture")
    root=tmp_path/"quarantine"
    root.mkdir(mode=0o700)
    with source.open("rb") as f:
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            yield source,root,f.fileno(),fd
        finally:
            os.close(fd)

def copy(fixture,**overrides):
    _,_,source,root=fixture
    options=dict(max_bytes=1024,reserve_bytes=0,cancelled=lambda:False,publication=nullcontext)
    options.update(overrides)
    return stage_copy(source,root,**options)

def test_integrity(fixture):
    source,root,_,_=fixture
    name,digest,size=copy(fixture)
    assert (root/name).read_bytes()==source.read_bytes()
    assert digest==hashlib.sha256(source.read_bytes()).hexdigest()
    assert size==source.stat().st_size
    assert (root/name).stat().st_mode&0o777==0o600
    assert list(root.iterdir())==[root/name]

def test_size_limit(fixture):
    with pytest.raises(ValueError):
        copy(fixture,max_bytes=1)
    assert not list(fixture[1].iterdir())

def test_capacity(fixture):
    with pytest.raises(OSError):
        copy(fixture,reserve_bytes=10**30)
    assert not list(fixture[1].iterdir())

def test_public_directory(fixture):
    fixture[1].chmod(0o755)
    with pytest.raises(PermissionError):
        copy(fixture)

@pytest.mark.parametrize("after",[0,1,2])
def test_cancel(fixture,after):
    calls=iter([False]*after+[True])
    with pytest.raises(InterruptedError):
        copy(fixture,cancelled=lambda:next(calls))
    assert not list(fixture[1].iterdir())

def test_publication_denied(fixture):
    @contextmanager
    def deny():
        raise PermissionError("denied")
        yield
    with pytest.raises(PermissionError):
        copy(fixture,publication=deny)
    assert not list(fixture[1].iterdir())

def test_mutation(fixture):
    @contextmanager
    def mutate():
        fixture[0].write_bytes(b"changed")
        yield
    with pytest.raises(OSError):
        copy(fixture,publication=mutate)
    assert not list(fixture[1].iterdir())

def test_collision(fixture,monkeypatch):
    from types import SimpleNamespace
    from nexus import library_quarantine_storage as storage
    monkeypatch.setattr(storage,"uuid4",lambda:SimpleNamespace(hex="fixed"))
    target=fixture[1]/"fixed"
    target.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        copy(fixture)
    assert target.read_bytes()==b"existing"
    assert list(fixture[1].iterdir())==[target]
