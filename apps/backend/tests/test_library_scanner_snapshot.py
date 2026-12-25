import hashlib
import os
import pytest
from nexus.library_scanner_snapshot import sealed_snapshot

def options(data):
    return dict(sha256=hashlib.sha256(data).hexdigest(),size=len(data),max_bytes=1024,cancelled=lambda:False)

def test_immutable(tmp_path):
    p=tmp_path/"source"
    p.write_bytes(b"fixture")
    with p.open("rb") as source:
        with sealed_snapshot(source.fileno(),**options(b"fixture")) as fd:
            p.write_bytes(b"changed")
            assert os.pread(fd,7,0)==b"fixture"
            with pytest.raises(PermissionError):
                os.pwrite(fd,b"x",0)
            with pytest.raises(PermissionError):
                os.ftruncate(fd,0)
        with pytest.raises(OSError):
            os.fstat(fd)

@pytest.mark.parametrize("data,expected",[(b"abc",b"abd"),(b"abc",b"ab"),(b"ab",b"abc")])
def test_identity(tmp_path,data,expected):
    p=tmp_path/"source"
    p.write_bytes(data)
    with p.open("rb") as source:
        with pytest.raises(RuntimeError):
            with sealed_snapshot(source.fileno(),**options(expected)):
                pytest.fail("Unverified snapshot published")

def test_cancel(tmp_path):
    p=tmp_path/"source"
    p.write_bytes(b"fixture")
    opts=options(b"fixture")
    opts["cancelled"]=lambda:True
    with p.open("rb") as source:
        with pytest.raises(InterruptedError):
            with sealed_snapshot(source.fileno(),**opts):
                pytest.fail("Cancelled snapshot published")

def test_budget(tmp_path):
    p=tmp_path/"source"
    p.write_bytes(b"fixture")
    opts=options(b"fixture")
    opts["max_bytes"]=1
    with p.open("rb") as source:
        with pytest.raises(ValueError):
            with sealed_snapshot(source.fileno(),**opts):
                pytest.fail("Over-budget snapshot published")
