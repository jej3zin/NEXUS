"""Offline BEP 3 qualification with a trusted controller's Unix socket pair."""
from dataclasses import dataclass, field
from hashlib import sha1, sha256
import json
import os
import re
import select
import socket
from struct import pack
from time import monotonic

from . import library_acquisition_queue as queue
from .library_acquisition_guardian import _check_db_directory, _transaction
from .library_acquisition_state import State
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_worker import worker_lease

QUALIFY = "library.acquisition.torrent.qualify"
MAX_SIZE = 1024 * 1024
BLOCK = 16384
_HEADER = b"\x13BitTorrent protocol" + bytes(8)
_NAME = re.compile(rb"[A-Za-z0-9][A-Za-z0-9_.-]{0,126}[A-Za-z0-9_-]|[A-Za-z0-9]")


def _digest(*values):
    return sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Manifest:
    info_hash: bytes
    piece_size: int
    hashes: tuple[bytes, ...]
    files: tuple[tuple[tuple[bytes, ...], int], ...]
    size: int


class _Reader:
    """Only parse the fixed dictionary shapes used by these offline fixtures."""
    def __init__(self, raw):
        self.raw = raw
        self.pos = 0

    def take(self, token):
        if not self.raw.startswith(token, self.pos):
            raise ValueError("Unexpected torrent field or encoding")
        self.pos += len(token)

    def number(self, end):
        stop = self.raw.find(end, self.pos, self.pos + 9)
        if stop < 0 or not re.fullmatch(rb"0|[1-9][0-9]*", self.raw[self.pos:stop]):
            raise ValueError("Invalid torrent integer")
        value = int(self.raw[self.pos:stop])
        self.pos = stop + 1
        return value

    def string(self, limit):
        size = self.number(b":")
        if not 1 <= size <= limit or self.pos + size > len(self.raw):
            raise ValueError("Invalid torrent field length")
        self.pos += size
        return self.raw[self.pos-size:self.pos]

    def component(self):
        value = self.string(128)
        if not _NAME.fullmatch(value):
            raise ValueError("Unsafe torrent name")
        return value

    def more(self):
        return self.raw[self.pos:self.pos+1] != b"e"


def parse_fixture(raw):
    """Canonical v1 info-only envelope. No tracker, web seed or extension keys."""
    if type(raw) is not bytes or not 1 <= len(raw) <= 32768:
        raise ValueError("Invalid torrent metadata budget")
    r = _Reader(raw)
    r.take(b"d4:info")
    start = r.pos
    files = []
    seen = set()
    if raw.startswith(b"d5:files", start):
        r.take(b"d5:filesl")
        while r.more():
            if len(files) >= 64:
                raise ValueError("Too many torrent files")
            r.take(b"d6:lengthi")
            size = r.number(b"e")
            r.take(b"4:pathl")
            parts = []
            while r.more():
                if len(parts) >= 8:
                    raise ValueError("Torrent path too deep")
                parts.append(r.component())
            r.take(b"ee")
            key = tuple(part.lower() for part in parts)
            if not key or any(key[:len(old)] == old or old[:len(key)] == key for old in seen):
                raise ValueError("Empty or conflicting torrent path")
            seen.add(key)
            files.append((tuple(parts), size))
        r.take(b"e4:name")
        r.component()
    else:
        r.take(b"d6:lengthi")
        size = r.number(b"e")
        r.take(b"4:name")
        files.append(((r.component(),), size))
    total = sum(size for _, size in files)
    if not 1 <= total <= MAX_SIZE or any(size == 0 for _, size in files):
        raise ValueError("Invalid torrent payload size")
    r.take(b"12:piece lengthi")
    length = r.number(b"e")
    if length not in (BLOCK, 2*BLOCK, 4*BLOCK, 8*BLOCK, 16*BLOCK):
        raise ValueError("Unsupported torrent piece size")
    r.take(b"6:pieces")
    hashes = r.string(20 * (MAX_SIZE // BLOCK))
    if len(hashes) != 20 * ((total + length - 1) // length):
        raise ValueError("Torrent piece count mismatch")
    r.take(b"ee")
    if r.pos != len(raw):
        raise ValueError("Trailing torrent metadata")
    return Manifest(sha1(raw[start:-1]).digest(), length,
                    tuple(hashes[i:i+20] for i in range(0, len(hashes), 20)),
                    tuple(files), total)


@dataclass(frozen=True)
class Fixture:
    metainfo: bytes = field(repr=False)
    expected_sha256: str
    peer_id: bytes
    max_bytes: int
    timeout_seconds: int = 5

    def __post_init__(self):
        if (type(self.expected_sha256) is not str or not queue._DIGEST.fullmatch(self.expected_sha256)
                or type(self.peer_id) is not bytes or len(self.peer_id) != 20
                or type(self.max_bytes) is not int or not 1 <= self.max_bytes <= MAX_SIZE
                or type(self.timeout_seconds) is not int or not 1 <= self.timeout_seconds <= 30):
            raise ValueError("Invalid torrent fixture policy")
        if parse_fixture(self.metainfo).size > self.max_bytes:
            raise ValueError("Torrent exceeds job budget")

    @property
    def source_digest(self):
        return _digest("torrent-v1-fixture", sha256(self.metainfo).hexdigest(), self.expected_sha256)

    @property
    def policy_digest(self):
        return _digest("unix-only-v1", self.source_digest, self.peer_id.hex(),
                       self.max_bytes, self.timeout_seconds)


@dataclass(frozen=True)
class Result:
    data: bytes = field(repr=False)
    file_sha256: tuple[str, ...]
    pieces_received: int


def _verify(manifest, index, piece):
    if sha1(piece).digest() != manifest.hashes[index]:
        raise ValueError("Torrent piece mismatch")


def _exchange(sock, manifest, fixture, prefix, check):
    def receive(length):
        data = bytearray()
        while len(data) < length:
            if select.select([sock], [], [], min(.05, check()))[0]:
                check()
                try:
                    chunk = sock.recv(length-len(data), socket.MSG_DONTWAIT)
                except BlockingIOError:
                    continue
                if not chunk:
                    raise ValueError("Truncated torrent response")
                data.extend(chunk)
        return bytes(data)

    def send(message):
        while message:
            if select.select([], [sock], [], min(.05, check()))[1]:
                check()
                try:
                    count = sock.send(message, socket.MSG_DONTWAIT)
                except BlockingIOError:
                    continue
                if count <= 0:
                    raise OSError("Torrent control write failed")
                message = message[count:]

    data = bytearray(prefix)
    length = manifest.piece_size
    if len(prefix) >= manifest.size or len(prefix) % length:
        raise ValueError("Expected complete prior pieces")
    first = len(prefix) // length
    for index in range(first):
        check()
        _verify(manifest, index, prefix[index*length:(index+1)*length])
    handshake = _HEADER + manifest.info_hash
    send(handshake + os.urandom(20))
    if receive(68) != handshake + fixture.peer_id:
        raise ValueError("Torrent peer or info hash mismatch")
    send(pack(">IB", 1, 2))  # interested, never unchoke or send content
    if receive(5) != pack(">IB", 1, 1):
        raise ValueError("Expected peer unchoke")
    for index in range(first, len(manifest.hashes)):
        size = min(length, manifest.size - len(data))
        piece = bytearray()
        while len(piece) < size:
            offset = len(piece)
            amount = min(BLOCK, size-offset)
            send(pack(">IBIII", 13, 6, index, offset, amount))
            if receive(13) != pack(">IBII", 9+amount, 7, index, offset):
                raise ValueError("Unexpected torrent response frame")
            piece.extend(receive(amount))
        _verify(manifest, index, piece)
        data.extend(piece)
    if len(data) != manifest.size or sha256(data).hexdigest() != fixture.expected_sha256:
        raise ValueError("Torrent artifact digest mismatch")
    hashes = []
    pos = 0
    for _, size in manifest.files:
        check()
        hashes.append(sha256(memoryview(data)[pos:pos+size]).hexdigest())
        pos += size
    return Result(bytes(data), tuple(hashes), len(manifest.hashes)-first)


def guarded_fetch_fixture(guardian, db, db_directory_fd, request_id, revision, *,
                          fixture, peer, cancelled, prefix=b""):
    """Borrow an unnamed local test socket. Controller owns closing both ends."""
    queue._validate_id(request_id)
    if (type(fixture) is not Fixture or type(prefix) is not bytes or len(prefix) > MAX_SIZE
            or type(revision) is not int or not 0 <= revision <= queue.MAX_REVISION
            or type(peer) is not socket.socket or peer.family != socket.AF_UNIX
            or peer.getsockopt(socket.SOL_SOCKET, socket.SO_DOMAIN) != socket.AF_UNIX
            or peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
            or peer.getsockname() or peer.getpeername() or peer.gettimeout() is not None):
        raise ValueError("Expected local torrent fixture and unnamed Unix stream")
    epoch = _authorize(guardian, (QUALIFY,))
    deadline = monotonic() + fixture.timeout_seconds

    def stopped():
        return cancelled() or monotonic() >= deadline

    def check():
        left = deadline - monotonic()
        if left <= 0:
            raise TimeoutError("Torrent fixture deadline exceeded")
        if _cancelled(guardian, epoch, cancelled):
            raise InterruptedError("Torrent qualification interrupted")
        return left

    def metadata():
        queue._require_transaction(db)
        job = queue._get(db, request_id)
        if (job.state is not State.TRANSFERRING or job.revision != revision
                or job.protocol is not queue.Protocol.BITTORRENT
                or job.source_digest != fixture.source_digest
                or job.policy_digest != fixture.policy_digest or job.max_bytes != fixture.max_bytes):
            raise PermissionError("Torrent fixture job mismatch")
        return job

    check()
    with worker_lease(db_directory_fd):
        _check_db_directory(db, db_directory_fd)
        original = _transaction(guardian, db, QUALIFY, metadata, cancelled=stopped, epoch=epoch)
        result = _exchange(peer, parse_fixture(fixture.metainfo), fixture, prefix, check)

        def finish():
            if metadata() != original:
                raise PermissionError("Torrent job changed")
            return result

        return _transaction(guardian, db, QUALIFY, finish, cancelled=stopped, epoch=epoch)
