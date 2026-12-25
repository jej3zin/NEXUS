from contextlib import contextmanager
import hashlib
import os
import pytest
from nexus import library_verified_hash as verified
from nexus.library_inventory import InventoryEntry

@pytest.fixture
def volume(tmp_path, monkeypatch):
    @contextmanager
    def pin(uuid, mountpoint):
        fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)
    monkeypatch.setattr(verified, "pin_volume", pin)
    monkeypatch.setattr(verified, "mount_id_matches", lambda *args: True)
    return tmp_path

def entry(volume, path):
    meta = os.stat(volume / os.fsdecode(path))
    return InventoryEntry(path, meta.st_size, meta.st_mtime_ns, meta.st_ino, meta.st_ctime_ns)

def run(volume, item, **kwargs):
    return verified.verified_hash("A", str(volume), item,
        cancelled=kwargs.pop("cancelled", lambda: False), max_bytes=1024, **kwargs)

def test_nested_regular(volume):
    (volume / "dir").mkdir()
    (volume / "dir/file").write_bytes(b"abc")
    result = run(volume, entry(volume, b"dir/file"))
    assert result.status == "complete"
    assert result.sha256 == hashlib.sha256(b"abc").hexdigest()

def test_replaced_file(volume):
    path = volume / "file"
    path.write_bytes(b"abc")
    item = entry(volume, b"file")
    path.rename(volume / "old")
    path.write_bytes(b"abc")
    assert run(volume, item).status == "changed"

def test_symlink(volume):
    (volume / "target").write_bytes(b"abc")
    (volume / "file").symlink_to("target")
    assert run(volume, entry(volume, b"file")).status == "changed"

def test_symlink_directory(volume):
    (volume / "target").mkdir()
    (volume / "target/file").write_bytes(b"abc")
    (volume / "dir").symlink_to("target", target_is_directory=True)
    assert run(volume, entry(volume, b"dir/file")).status == "unavailable"

def test_mount_changed(volume, monkeypatch):
    (volume / "file").write_bytes(b"abc")
    monkeypatch.setattr(verified, "mount_id_matches", lambda *args: False)
    assert run(volume, entry(volume, b"file")).status == "changed"

def test_replaced_during_hash(volume, monkeypatch):
    path = volume / "file"
    path.write_bytes(b"abc")
    item = entry(volume, b"file")
    original = verified.hash_descriptor
    def replace(fd, **kwargs):
        result = original(fd, **kwargs)
        path.rename(volume / "old")
        path.write_bytes(b"abc")
        return result
    monkeypatch.setattr(verified, "hash_descriptor", replace)
    assert run(volume, item).status == "changed"

@pytest.mark.parametrize("path", [b"", b"/file", b"../file", b"a//b", bytes([0])])
def test_invalid_path(volume, path):
    with pytest.raises(ValueError):
        run(volume, InventoryEntry(path, 0, 0, 0, 0))

def test_cancelled(volume):
    (volume / "file").touch()
    assert run(volume, entry(volume, b"file"), cancelled=lambda: True).status == "cancelled"


def test_ancestor_replaced_during_hash(volume, monkeypatch):
    directory = volume / "dir"
    directory.mkdir()
    (directory / "file").write_bytes(b"abc")
    item = entry(volume, b"dir/file")
    original = verified.hash_descriptor

    def replace(fd, **kwargs):
        result = original(fd, **kwargs)
        directory.rename(volume / "old")
        directory.mkdir()
        (directory / "file").write_bytes(b"abc")
        return result

    monkeypatch.setattr(verified, "hash_descriptor", replace)
    assert run(volume, item).status == "changed"
