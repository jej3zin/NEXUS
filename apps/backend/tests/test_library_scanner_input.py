import hashlib
import os
import pytest
from nexus.library_scanner_input import verified_input

NAME="a"*32
DATA=b"harmless fixture"

@pytest.fixture
def obj(tmp_path):
    root=tmp_path/"private"
    root.mkdir(mode=0o700)
    path=root/NAME
    path.write_bytes(DATA)
    path.chmod(0o600)
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    try:
        yield root,path,fd
    finally:
        os.close(fd)

def open_input(obj,**changes):
    return verified_input(obj[2],**(dict(name=NAME,sha256=hashlib.sha256(DATA).hexdigest(),
        size=len(DATA),max_bytes=1024,cancelled=lambda:False)|changes))

def test_valid(obj):
    with open_input(obj) as fd:
        assert os.read(fd,1024)==DATA
    with pytest.raises(OSError):
        os.fstat(fd)

@pytest.mark.parametrize("changes",[
    {"name":"../escape"},{"sha256":"invalid"},{"size":-1},{"max_bytes":1},
])
def test_invalid_metadata(obj,changes):
    with pytest.raises(ValueError):
        with open_input(obj,**changes):
            pytest.fail("Unexpected access")

def test_modified(obj):
    obj[1].write_bytes(b"x"*len(DATA))
    with pytest.raises(RuntimeError):
        with open_input(obj):
            pytest.fail("Unexpected access")

def test_symlink(obj):
    obj[1].unlink()
    obj[1].symlink_to("/dev/null")
    with pytest.raises(OSError):
        with open_input(obj):
            pytest.fail("Unexpected access")

def test_hardlink(obj):
    os.link(obj[1],obj[0]/"alias")
    with pytest.raises(PermissionError):
        with open_input(obj):
            pytest.fail("Unexpected access")

def test_permissions(obj):
    obj[1].chmod(0o644)
    with pytest.raises(PermissionError):
        with open_input(obj):
            pytest.fail("Unexpected access")

def test_cancelled(obj):
    with pytest.raises(InterruptedError):
        with open_input(obj,cancelled=lambda:True):
            pytest.fail("Unexpected access")
