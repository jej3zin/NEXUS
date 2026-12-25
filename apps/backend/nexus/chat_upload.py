"""Ephemeral, request-bound attachment bundles; no memory or model writes."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
import os
import re
from tempfile import TemporaryFile
from threading import RLock
from time import monotonic
from uuid import UUID

MIB = 1024 * 1024
CHUNK_BYTES = 256 * 1024
MAX_BUNDLES = 4
MAX_RESERVED = 16 * MIB
TTL = 300
IMAGES = frozenset({"png", "jpeg"})
VIDEOS = frozenset({"mp4", "webm"})
MEDIA = VIDEOS | {"wav", "mp3", "ogg", "flac"}
KINDS = IMAGES | MEDIA | {"txt", "pdf", "docx"}


def declaration(files):
    if not isinstance(files, list) or not 1 <= len(files) <= 4:
        raise ValueError("Invalid attachment count")
    result = []
    for f in files:
        if not isinstance(f, dict) or set(f) != {"kind", "size", "digest"}:
            raise ValueError("Invalid attachment declaration")
        kind, size, digest = f["kind"], f["size"], f["digest"]
        if (not isinstance(kind, str) or kind not in KINDS or type(size) is not int
                or not 1 <= size <= 8*MIB or not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("Invalid attachment declaration")
        result.append((kind, size, digest))
    limit = 8*MIB if all(k in IMAGES for k, _, _ in result) else 2*MIB
    if sum(s for _, s, _ in result) > limit or sum(k in MEDIA for k, _, _ in result) > 1:
        raise ValueError("Attachment budget exceeded")
    return tuple(result)


def actions(files):
    required = ["chat.generate"]
    if any(k in IMAGES or k in VIDEOS for k, _, _ in files):
        required.append("vision.analyze")
    if any(k not in IMAGES for k, _, _ in files):
        required.append("documents.read")
    return tuple(required)


def valid_id(key):
    if not isinstance(key, str) or str(UUID(key)) != key:
        raise ValueError("Invalid chat request identifier")
    return key


@dataclass
class Bundle:
    files: tuple
    handles: list
    received: list
    epoch: int
    expires: float


class ChatUploads:
    def __init__(self, guardian, *, directory=None, clock=monotonic, enabled=True):
        self.guardian = guardian
        self.enabled = enabled
        self.directory = directory
        self.clock = clock
        self.lock = RLock()
        self.bundles = {}
        self.closed = False

    def _drop(self, key):
        for handle in self.bundles.pop(key).handles:
            handle.close()

    def _prune(self):
        # Called with Guardian and bundle locks held, in that order.
        for key, item in list(self.bundles.items()):
            if (item.epoch != self.guardian.epoch or item.expires <= self.clock()
                    or self.guardian.status()["stopped"]
                    or any(self.guardian.policy.evaluate(a) != "allow" for a in actions(item.files))):
                self._drop(key)

    def cleanup(self):
        with self.guardian.lock, self.lock:
            self._prune()

    def _get(self, key):
        if not self.enabled:
            raise PermissionError("Temporary chat uploads disabled")
        if self.closed:
            raise RuntimeError("Chat upload service closed")
        valid_id(key)
        if key not in self.bundles:
            raise ValueError("Chat upload unavailable")
        return self.bundles[key]

    def _status(self, key, item):
        return {"request_id": key, "chunk_bytes": CHUNK_BYTES, "session_only": True,
                "files": [{"kind": k, "size": s, "digest": d, "received": n}
                          for (k, s, d), n in zip(item.files, item.received)],
                "complete": all(s == n for (_, s, _), n in zip(item.files, item.received))}

    def begin(self, key, files):
        valid_id(key)
        specs = declaration(files)
        g = self.guardian
        with g.lock, self.lock:
            self._prune()
            if not self.enabled:
                raise PermissionError("Temporary chat uploads disabled")
            if self.closed:
                raise RuntimeError("Chat upload service closed")
            required = actions(specs)
            for a in required:
                g.require(a)
            with g.authorized_publication(g.epoch, required):
                if key in self.bundles:
                    item = self._get(key)
                    if item.files != specs:
                        raise ValueError("Conflicting attachment declaration")
                    return self._status(key, item)
                reserved = sum(s for b in self.bundles.values() for _, s, _ in b.files)
                if len(self.bundles) >= MAX_BUNDLES or reserved + sum(s for _, s, _ in specs) > MAX_RESERVED:
                    raise ValueError("Chat upload capacity reached")
                handles = []
                try:
                    for _ in specs:
                        handles.append(TemporaryFile(mode="w+b", buffering=0, dir=self.directory))
                except BaseException:
                    for handle in handles:
                        handle.close()
                    raise
                item = Bundle(specs, handles, [0]*len(specs), g.epoch, self.clock()+TTL)
                self.bundles[key] = item
                return self._status(key, item)

    @contextmanager
    def _access(self, key, *, expected_epoch=None):
        g = self.guardian
        with g.lock, self.lock:
            if expected_epoch is not None and g.epoch != expected_epoch:
                raise PermissionError("Chat upload authorization changed")
            self._prune()
            item = self._get(key)
            required = actions(item.files)
            for a in required:
                g.require(a)
            with g.authorized_publication(item.epoch, required):
                yield item

    def status(self, key):
        with self._access(key) as item:
            return self._status(key, item)

    def append(self, key, index, offset, data):
        if (type(index) is not int or type(offset) is not int or offset < 0
                or not isinstance(data, bytes) or not 1 <= len(data) <= CHUNK_BYTES):
            raise ValueError("Invalid chat upload chunk")
        with self._access(key) as item:
            if not 0 <= index < len(item.files):
                raise ValueError("Invalid attachment index")
            received, size, handle = item.received[index], item.files[index][1], item.handles[index]
            if offset > received or offset + len(data) > size:
                raise ValueError("Invalid chat upload offset")
            try:
                if os.fstat(handle.fileno()).st_size != received:
                    raise OSError("Temporary attachment size changed")
                if offset < received:
                    if offset+len(data) > received:
                        raise ValueError("Conflicting retry")
                    handle.seek(offset)
                    if handle.read(len(data)) != data:
                        raise ValueError("Conflicting retry")
                else:
                    handle.seek(received)
                    if handle.write(data) != len(data):
                        raise OSError("Incomplete attachment write")
                    item.received[index] += len(data)
            except OSError:
                self._drop(key)
                raise
            item.expires = self.clock()+TTL
            return self._status(key, item)

    def consume(self, key, *, expected_epoch=None):
        """Internal one-use handoff; caller must revalidate epoch before inference."""
        with self._access(key, expected_epoch=expected_epoch) as item:
            if expected_epoch is not None and item.epoch != expected_epoch:
                raise PermissionError("Chat upload authorization changed")
            if any(s != n for (_, s, _), n in zip(item.files, item.received)):
                raise ValueError("Incomplete chat upload")
            result = []
            try:
                for (kind, size, digest), handle in zip(item.files, item.handles):
                    if os.fstat(handle.fileno()).st_size != size:
                        raise OSError("Temporary attachment size changed")
                    handle.seek(0)
                    data = handle.read(size+1)
                    if len(data) != size or not compare_digest(sha256(data).hexdigest(), digest):
                        raise ValueError("Chat upload digest mismatch")
                    result.append((kind, data))
                return item.epoch, result
            finally:
                self._drop(key)

    def discard(self, key):
        # Erasure requires no content permission; the native bearer boundary
        # still authenticates the caller. Never returns content or metadata.
        valid_id(key)
        with self.guardian.lock, self.lock:
            self._prune()
            if key in self.bundles:
                self._drop(key)
            return {"discarded": True}

    def close(self):
        with self.lock:
            self.closed = True
            for key in list(self.bundles):
                self._drop(key)
