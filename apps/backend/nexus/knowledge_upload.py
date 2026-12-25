"""Session-only, bounded resumable transfer. No persistent knowledge writes."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
import os
import re
from tempfile import TemporaryFile
from typing import BinaryIO
from secrets import token_hex
from threading import RLock
from time import monotonic

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGED_BYTES = 64 * 1024 * 1024
CHUNK_BYTES = 256 * 1024
MAX_SESSIONS = 2
TTL = 900
KINDS = frozenset({"txt", "jsonl", "json", "csv", "xml", "sqlite"})
READ = ("learning.read",)


@dataclass
class Upload:
    kind: str
    size: int
    digest: str
    epoch: int
    expires: float
    file: BinaryIO
    received: int = 0
    paged: bool = False


class Uploads:
    def __init__(self, guardian, *, clock=monotonic, directory=None, enabled=True):
        self.guardian = guardian
        self.enabled = enabled
        self.clock = clock
        self.directory = directory
        self.lock = RLock()
        self.sessions = {}
        self.processing = False
        self.closed = False

    @contextmanager
    def _access(self):
        g = self.guardian
        with g.lock:
            if not self.enabled:
                raise PermissionError("Temporary knowledge uploads disabled")
            g.require("learning.read")
            epoch = g.epoch
        with g.authorized_publication(epoch, READ), self.lock:
            if self.closed:
                raise RuntimeError("Upload service closed")
            self._prune(epoch)
            yield epoch

    def _prune(self, epoch):
        now = self.clock()
        for key, item in list(self.sessions.items()):
            if item.epoch != epoch or item.expires <= now:
                self._drop(key)

    def cleanup(self):
        """Close expired or revoked temporary files without reading content."""
        g = self.guardian
        with g.lock, self.lock:
            if not self.sessions:
                return
            if (not self.enabled or self.closed or g.status()["stopped"]
                    or g.policy.evaluate("learning.read") != "allow"):
                for key in list(self.sessions):
                    self._drop(key)
            else:
                self._prune(g.epoch)

    def _drop(self, key):
        self.sessions.pop(key).file.close()

    def _get(self, key):
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{32}", key) or key not in self.sessions:
            raise ValueError("Upload unavailable or expired")
        return self.sessions[key]

    def _status(self, key, item):
        return {"upload_id": key, "kind": item.kind, "size": item.size, "received": item.received,
                "file_digest": item.digest, "complete": item.received == item.size,
                "session_only": True, "chunk_bytes": CHUNK_BYTES, "paged": item.paged}

    def begin(self, kind, size, digest, *, paged=False):
        if type(paged) is not bool or (paged and kind not in {"txt", "jsonl"}):
            raise ValueError("Invalid paged upload mode")
        limit = MAX_PAGED_BYTES if paged else MAX_BYTES
        if kind not in KINDS or type(size) is not int or not 1 <= size <= limit or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid upload declaration")
        with self._access() as epoch:
            if len(self.sessions) >= MAX_SESSIONS:
                raise ValueError("Upload capacity reached")
            key = token_hex(16)
            file = TemporaryFile(mode="w+b", buffering=0, dir=self.directory)
            item = Upload(kind, size, digest, epoch, self.clock() + TTL, file, paged=paged)
            self.sessions[key] = item
            return self._status(key, item)

    def status(self, key):
        with self._access():
            return self._status(key, self._get(key))

    def append(self, key, offset, data):
        if type(offset) is not int or offset < 0 or not isinstance(data, bytes) or not 1 <= len(data) <= CHUNK_BYTES:
            raise ValueError("Invalid upload chunk")
        with self._access():
            item = self._get(key)
            received = item.received
            if offset > received or offset + len(data) > item.size:
                raise ValueError("Invalid upload offset or size")
            if offset < received:
                if offset + len(data) > received:
                    raise ValueError("Conflicting upload retry")
                try:
                    item.file.seek(offset)
                    old = item.file.read(len(data))
                except OSError:
                    self._drop(key)
                    raise
                if old != data:
                    raise ValueError("Conflicting upload retry")
            else:
                try:
                    if os.fstat(item.file.fileno()).st_size != received:
                        raise OSError("Temporary upload size changed")
                    item.file.seek(received)
                    if item.file.write(data) != len(data):
                        raise OSError("Incomplete temporary upload write")
                except OSError:
                    # Do not advertise a resumable offset after a partial write.
                    self._drop(key)
                    raise
                item.received += len(data)
            item.expires = self.clock() + TTL
            return self._status(key, item)

    def discard(self, key):
        # The authenticated local caller may erase even after read revocation.
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{32}", key):
            raise ValueError("Invalid upload identifier")
        with self.guardian.lock, self.lock:
            if key in self.sessions:
                self._drop(key)
            return {"discarded": True}

    def cancelled(self, key, epoch):
        # Called inside the existing stage publication lease. Do not acquire
        # Guardian locks here; all writes to sessions use Guardian -> lock.
        with self.lock:
            item = self.sessions.get(key)
            return self.closed or item is None or item.epoch != epoch or item.expires <= self.clock()

    @contextmanager
    def complete(self, key):
        with self._access() as epoch:
            item = self._get(key)
            if item.paged or self.processing or item.received != item.size:
                raise ValueError("Upload incomplete or another operation running")
            try:
                if os.fstat(item.file.fileno()).st_size != item.size:
                    raise OSError("Temporary upload size changed")
                item.file.seek(0)
                data = item.file.read(item.size + 1)
            except OSError:
                self._drop(key)
                raise
            if len(data) != item.size or not compare_digest(sha256(data).hexdigest(), item.digest):
                self._drop(key)
                raise ValueError("Upload digest mismatch")
            kind = item.kind
            self.processing = True
        try:
            yield kind, data, epoch
        finally:
            with self.lock:
                self.processing = False

    @contextmanager
    def complete_stream(self, key):
        """Independent read cursor; discard may close the original descriptor."""
        with self._access() as epoch:
            item = self._get(key)
            if not item.paged or self.processing or item.received != item.size:
                raise ValueError("Paged upload incomplete or unavailable")
            if os.fstat(item.file.fileno()).st_size != item.size:
                self._drop(key)
                raise OSError("Temporary upload size changed")
            fd = os.dup(item.file.fileno())
            kind, size, digest = item.kind, item.size, item.digest
            self.processing = True
        try:
            # pread avoids changing the shared file offset during retries.
            class Reader:
                offset = 0

                def read(self, amount):
                    data = os.pread(fd, amount, self.offset)
                    self.offset += len(data)
                    return data

            yield kind, Reader(), size, digest, epoch
        finally:
            try:
                os.close(fd)
            finally:
                with self.lock:
                    self.processing = False

    def close(self):
        with self.lock:
            self.closed = True
            for key in list(self.sessions):
                self._drop(key)
