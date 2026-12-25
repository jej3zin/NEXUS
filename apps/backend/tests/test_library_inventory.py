from contextlib import contextmanager
import os

import pytest

from nexus import library_inventory as inventory


@pytest.fixture
def volume(tmp_path, monkeypatch):
    @contextmanager
    def pin(*args):
        fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)
    monkeypatch.setattr(inventory, "pin_volume", pin)
    monkeypatch.setattr(inventory, "mount_id_matches", lambda *args: True)
    return tmp_path


def scan(**kwargs):
    return inventory.scan_volume("ABCD", "/fixture",
        cancelled=kwargs.pop("cancelled", lambda: False), **kwargs)


def test_nested_files(volume):
    (volume / "sub").mkdir()
    (volume / "sub" / "a").write_bytes(b"abc")
    result = scan()
    assert result.complete
    assert [(e.path, e.size) for e in result.entries] == [(b"sub/a", 3)]


def test_symlinks_and_fifo(volume):
    (volume / "link").symlink_to("/etc")
    os.mkfifo(volume / "fifo")
    assert scan() == inventory.InventoryResult((), True, None)


def test_non_utf8_name(volume):
    name = os.fsencode(volume) + b"/file-\xff"
    with open(name, "wb") as stream:
        stream.write(b"x")
    assert scan().entries[0].path == b"file-\xff"


def test_hardlinks_distinct(volume):
    (volume / "a").write_bytes(b"x")
    os.link(volume / "a", volume / "b")
    result = scan()
    assert result.complete
    assert {e.path for e in result.entries} == {b"a", b"b"}
    assert len({e.inode for e in result.entries}) == 1


def test_entry_limit(volume):
    for name in ("a", "b"):
        (volume / name).touch()
    result = scan(max_entries=1)
    assert not result.complete and result.reason == "entry_limit"
    assert len(result.entries) == 1


def test_exact_limit(volume):
    (volume / "a").touch()
    assert scan(max_entries=1).complete


def test_depth_limit(volume):
    (volume / "sub").mkdir()
    result = scan(max_depth=0)
    assert not result.complete and result.reason == "depth_limit"


def test_cancelled(volume):
    result = scan(cancelled=lambda: True)
    assert not result.complete and result.reason == "cancelled"


def test_timeout(volume, monkeypatch):
    times = iter([0, 10])
    monkeypatch.setattr(inventory, "monotonic", lambda: next(times))
    assert scan(timeout_seconds=1).reason == "timeout"


def test_mount_replaced(volume, monkeypatch):
    monkeypatch.setattr(inventory, "mount_id_matches", lambda *args: False)
    assert scan().reason == "mount_changed"


@pytest.mark.parametrize("kind", ["file", "directory"])
def test_nested_mount(volume, monkeypatch, kind):
    target = volume / "target"
    target.mkdir() if kind == "directory" else target.touch()
    ids = iter([1, 2])
    monkeypatch.setattr(inventory, "_mount_id", lambda fd: next(ids))
    result = scan()
    assert not result.complete
    assert result.reason == kind + "_changed"


def test_unavailable(volume, monkeypatch):
    @contextmanager
    def fail(*args):
        raise OSError("unavailable")
        yield
    monkeypatch.setattr(inventory, "pin_volume", fail)
    assert scan().reason == "unavailable"


@pytest.mark.parametrize("kwargs", [
    {"max_entries": 0}, {"max_entries": True}, {"max_entries": 10001},
    {"max_depth": -1}, {"max_depth": 33}, {"timeout_seconds": 0},
    {"timeout_seconds": 61},
])
def test_invalid_budget(volume, kwargs):
    with pytest.raises(ValueError):
        scan(**kwargs)


def test_directory_mutation(volume, monkeypatch):
    (volume / "a").touch()
    original = inventory.os.fstat
    calls = 0

    def changed(fd):
        nonlocal calls
        result = original(fd)
        if result.st_ino == volume.stat().st_ino and result.st_dev == volume.stat().st_dev:
            calls += 1
            if calls == 3:
                from types import SimpleNamespace
                return SimpleNamespace(st_mtime_ns=result.st_mtime_ns + 1,
                                       st_ctime_ns=result.st_ctime_ns)
        return result

    monkeypatch.setattr(inventory.os, "fstat", changed)
    result = scan()
    assert not result.complete
    assert result.reason == "directory_changed"
