import hashlib
import os

import pytest

from nexus import library_hash as hashing


def run(fd, **kwargs):
    return hashing.hash_descriptor(fd,
        cancelled=kwargs.pop("cancelled", lambda: False),
        max_bytes=kwargs.pop("max_bytes", 10 * 1024 * 1024), **kwargs)


@pytest.mark.parametrize("data", [b"", b"abc", b"x" * (2 * hashing.CHUNK_BYTES + 17)])
def test_digest_and_offset(tmp_path, data):
    path = tmp_path / "source"
    path.write_bytes(data)
    with path.open("rb") as stream:
        stream.seek(1)
        result = run(stream.fileno())
        assert result == hashing.HashResult("complete", hashlib.sha256(data).hexdigest(), len(data))
        assert stream.tell() == 1
    assert path.read_bytes() == data


def test_byte_limit(tmp_path):
    path = tmp_path / "source"
    path.write_bytes(b"abc")
    with path.open("rb") as stream:
        assert run(stream.fileno(), max_bytes=2) == hashing.HashResult("byte_limit")


def test_cancelled_mid_read(tmp_path):
    path = tmp_path / "source"
    path.write_bytes(b"x" * (hashing.CHUNK_BYTES + 1))
    checks = iter([False, False, True])
    with path.open("rb") as stream:
        assert run(stream.fileno(), cancelled=lambda: next(checks)) == hashing.HashResult("cancelled")


def test_timeout(tmp_path, monkeypatch):
    times = iter([0, 31])
    monkeypatch.setattr(hashing, "monotonic", lambda: next(times))
    assert run(-1) == hashing.HashResult("timeout")


def test_unavailable():
    assert run(-1) == hashing.HashResult("unavailable")


def test_not_regular(tmp_path):
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert run(fd) == hashing.HashResult("not_regular")
    finally:
        os.close(fd)


@pytest.mark.parametrize("change", ["truncate", "append", "overwrite"])
def test_changed(tmp_path, monkeypatch, change):
    path = tmp_path / "source"
    path.write_bytes(b"abc")
    original = os.pread
    changed = False

    def read(fd, count, offset):
        nonlocal changed
        data = original(fd, count, offset)
        if not changed:
            changed = True
            if change == "append":
                with path.open("ab") as stream:
                    stream.write(b"d")
            else:
                path.write_bytes(b"" if change == "truncate" else b"xyz")
                if change == "overwrite":
                    meta = path.stat()
                    os.utime(path, ns=(meta.st_atime_ns, meta.st_mtime_ns + 1000000000))
        return data

    monkeypatch.setattr(hashing.os, "pread", read)
    with path.open("rb") as stream:
        assert run(stream.fileno()) == hashing.HashResult("changed")


@pytest.mark.parametrize("kwargs", [{"max_bytes": -1}, {"max_bytes": True},
    {"max_bytes": 2**63}, {"timeout_seconds": 0}, {"timeout_seconds": 301}])
def test_invalid_budget(kwargs):
    with pytest.raises(ValueError):
        run(-1, **kwargs)
