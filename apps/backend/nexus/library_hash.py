"""Streaming content identity for trusted internal callers.

Caller must pin and validate the source descriptor and enforce Guardian.
No path opening, persistence, source writes or authorization here.
"""
from dataclasses import dataclass
import hashlib
import os
import stat
from time import monotonic

CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class HashResult:
    status: str
    sha256: str | None = None
    size: int | None = None


def _fingerprint(meta):
    return (meta.st_dev, meta.st_ino, meta.st_size,
            meta.st_mtime_ns, meta.st_ctime_ns)


def hash_descriptor(fd, *, cancelled, max_bytes, timeout_seconds=30):
    """Read with pread, preserving caller offset; never publish partial hashes."""
    if (type(max_bytes) is not int or not 0 <= max_bytes <= 2**63 - 1
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300):
        raise ValueError("Invalid hashing budget")
    deadline = monotonic() + timeout_seconds

    def stop():
        if cancelled():
            return "cancelled"
        if monotonic() >= deadline:
            return "timeout"
        return None

    try:
        reason = stop()
        if reason:
            return HashResult(reason)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            return HashResult("not_regular")
        if before.st_size > max_bytes:
            return HashResult("byte_limit")
        digest = hashlib.sha256()
        offset = 0
        while offset < before.st_size:
            reason = stop()
            if reason:
                return HashResult(reason)
            data = os.pread(fd, min(CHUNK_BYTES, before.st_size - offset), offset)
            if not data:
                return HashResult("changed")
            digest.update(data)
            offset += len(data)
        if os.pread(fd, 1, offset):
            return HashResult("changed")
        after = os.fstat(fd)
        if _fingerprint(before) != _fingerprint(after):
            return HashResult("changed")
        reason = stop()
        if reason:
            return HashResult(reason)
        return HashResult("complete", digest.hexdigest(), offset)
    except OSError:
        return HashResult("unavailable")
