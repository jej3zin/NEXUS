import os
import stat
from hashlib import sha256

import pytest
from nexus import knowledge_upload as k
from test_knowledge_upload import Guardian


@pytest.fixture
def disk(tmp_path):
    clock = [0]
    guardian = Guardian()
    uploads = k.Uploads(guardian, clock=lambda: clock[0], directory=tmp_path)
    yield uploads, guardian, clock, tmp_path
    uploads.close()


def begin(u, data=b"abcdef"):
    return u.begin("txt", len(data), sha256(data).hexdigest())["upload_id"]


def test_private_unnamed_file_and_cleanup(disk):
    u, _, _, path = disk
    key = begin(u)
    handle = u.sessions[key].file
    info = os.fstat(handle.fileno())
    assert stat.S_ISREG(info.st_mode) and info.st_nlink == 0
    assert stat.S_IMODE(info.st_mode) == 0o600
    assert list(path.iterdir()) == []
    u.append(key, 0, b"abc")
    assert os.fstat(handle.fileno()).st_size == 3
    u.discard(key)
    assert handle.closed and list(path.iterdir()) == []


def test_expiry_epoch_and_close_release_handles(disk):
    u, g, clock, _ = disk
    a = begin(u)
    first = u.sessions[a].file
    clock[0] += k.TTL
    b = begin(u)
    assert first.closed
    second = u.sessions[b].file
    g.epoch += 1
    c = begin(u)
    assert second.closed
    third = u.sessions[c].file
    u.close()
    assert third.closed and not u.sessions


def test_short_write_discards_session(disk, monkeypatch):
    u, _, _, _ = disk
    key = begin(u)
    handle = u.sessions[key].file
    original = handle.write
    monkeypatch.setattr(handle, "write", lambda data: original(data[:1]))
    with pytest.raises(OSError, match="Incomplete"):
        u.append(key, 0, b"abc")
    assert handle.closed and key not in u.sessions


def test_failed_write_discards_session(disk, monkeypatch):
    u, _, _, _ = disk
    key = begin(u)
    handle = u.sessions[key].file
    def fail(data):
        raise OSError("disk full")
    monkeypatch.setattr(handle, "write", fail)
    with pytest.raises(OSError, match="disk full"):
        u.append(key, 0, b"abc")
    assert handle.closed and key not in u.sessions


def test_changed_bytes_rejected(disk):
    u, _, _, _ = disk
    key = begin(u)
    u.append(key, 0, b"abcdef")
    handle = u.sessions[key].file
    handle.seek(0)
    handle.write(b"z")
    with pytest.raises(ValueError, match="digest"):
        with u.complete(key):
            pytest.fail("corrupt data exposed")
    assert handle.closed and key not in u.sessions


def test_changed_size_rejected(disk):
    u, _, _, _ = disk
    key = begin(u)
    u.append(key, 0, b"abcdef")
    handle = u.sessions[key].file
    handle.truncate(2)
    with pytest.raises(OSError, match="size changed"):
        with u.complete(key):
            pytest.fail("truncated data exposed")
    assert handle.closed and key not in u.sessions


def test_open_failure_does_not_consume_capacity(disk, monkeypatch):
    u, _, _, _ = disk
    def fail(**kwargs):
        raise OSError("no space")
    monkeypatch.setattr(k, "TemporaryFile", fail)
    with pytest.raises(OSError, match="no space"):
        begin(u)
    assert not u.sessions
