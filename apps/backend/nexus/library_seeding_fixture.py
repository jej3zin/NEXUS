"""Bounded synthetic v1 upload qualification, never real-file seeding.

Only generated in-module bytes and a controller-created anonymous, same-process
Unix stream. No filesystem payload, external broker, native engine or routes.
"""
from dataclasses import dataclass, field
from hashlib import sha1, sha256
import json
import os
import select
from secrets import token_hex
import socket
from struct import pack, unpack
from time import monotonic, time, sleep

from .guardian import Decision
from . import library_acquisition_torrent as torrent
from . import library_seeding_guardian as gates
from . import library_seeding_queue as queue
from . import library_seeding_ledger as ledger
from .library_acquisition_guardian import _check_db_directory
from .library_acquisition_handoff import _database_identity
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_worker import worker_lease
from .library_seeding_state import State

QUALIFY = "library.seeding.fixture.qualify"
UPLOAD = "library.seeding.fixture.upload.approve"
RECOVER_FIXTURE = "library.seeding.fixture.recover"
_HEADER = b"\x13BitTorrent protocol" + bytes(8)
_SENDER = b"-NX1250-FIXTURE-SEED"
_CHUNK = 4096
_POLL = .02
_RIGHTS = sha256(b"NEXUS generated synthetic bytes only; no real redistribution rights").hexdigest()
_POLICY = sha256(b"NEXUS isolated synthetic v1 strict consecutive full pieces v1").hexdigest()


def fixture_bytes():
    """Construct known harmless bytes, with different pieces and a short tail."""
    return bytes(range(256))*64 + bytes(reversed(range(256)))*64 + b"NEXUS synthetic tail"


def fixture_metainfo():
    data = fixture_bytes()
    hashes = b"".join(sha1(data[i:i+torrent.BLOCK]).digest()
                      for i in range(0, len(data), torrent.BLOCK))
    return (b"d4:infod6:lengthi" + str(len(data)).encode() + b"e4:name11:fixture.bin"
            b"12:piece lengthi16384e6:pieces" + str(len(hashes)).encode() + b":" + hashes + b"ee")


def _audience(peer_id):
    if type(peer_id) is not bytes or len(peer_id) != 20 or peer_id == _SENDER:
        raise ValueError("Expected distinct synthetic peer ID")
    return sha256(b"NEXUS isolated fixture peer v1\0" + peer_id).hexdigest()


def fixture_intent(request_id, peer_id, *, max_upload_bytes, max_rate_bytes_per_sec,
                   max_runtime_seconds, expires_at):
    """Build metadata only; caller separately seeks explicit planning approval."""
    data, meta = fixture_bytes(), fixture_metainfo()
    return queue.Intent(request_id, sha256(data).hexdigest(), sha256(meta).hexdigest(),
                        _RIGHTS, _POLICY, _audience(peer_id), len(data),
                        max_upload_bytes, max_rate_bytes_per_sec, max_runtime_seconds,
                        1, expires_at)


def _identity(peer):
    if (type(peer) is not socket.socket
            or peer.getsockopt(socket.SOL_SOCKET, socket.SO_DOMAIN) != socket.AF_UNIX
            or peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
            or peer.getsockname() or peer.getpeername() or peer.get_inheritable()):
        raise ValueError("Expected connected noninheritable anonymous Unix stream")
    pid, uid, _ = unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if (pid, uid) != (os.getpid(), os.getuid()):
        raise PermissionError("Expected same-process synthetic peer")
    info = os.fstat(peer.fileno())
    return info.st_dev, info.st_ino, pid, uid


@dataclass(frozen=True)
class Attempt:
    """Fresh local attempt binding; controller relinquishes the serving endpoint."""
    peer_id: bytes
    peer: socket.socket = field(repr=False)
    nonce: str = field(default_factory=lambda: token_hex(16), init=False, repr=False)
    endpoint: tuple = field(init=False, repr=False)

    def __post_init__(self):
        _audience(self.peer_id)
        object.__setattr__(self, "endpoint", _identity(self.peer))


def approval_scope(intent, revision, attempt):
    """Exact intent/revision/peer/socket/nonce binding, not external identity."""
    if (type(intent) is not queue.Intent or type(revision) is not int
            or not 0 <= revision < queue.MAX_REVISION or type(attempt) is not Attempt
            or _audience(attempt.peer_id) != intent.audience_digest
            or _identity(attempt.peer) != attempt.endpoint):
        raise ValueError("Invalid synthetic upload scope")
    intent.__post_init__()
    values = (intent.scope(), revision, attempt.peer_id.hex(),
              attempt.endpoint, attempt.nonce)
    return "library.seeding.fixture.attempt.v1:" + sha256(
        json.dumps(values, separators=(",", ":")).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Result:
    intent_scope: str
    revision: int
    payload_bytes: int
    pieces: int
    sha256: str
    elapsed_seconds: float
    production_qualified: bool = field(default=False, init=False)


def guarded_upload_fixture(guardian, db, directory_fd, request_id, revision, *,
                           attempt, approval, cancelled):
    """Own and always close peer. One attempt only; plan remains PROPOSED.

    The controller owns the other socket and must not share descriptors.
    Receipt measures bytes accepted by the kernel, not remote delivery;
    independent fixture receiver checks exact content. Reservations are durable.
    """
    if type(attempt) is not Attempt:
        raise ValueError("Expected synthetic attempt")
    try:
        return _upload(guardian, db, directory_fd, request_id, revision,
                       attempt, approval, cancelled)
    finally:
        attempt.peer.close()


def _upload(guardian, db, directory_fd, request_id, revision,
            attempt, approval, cancelled):
    started = monotonic()
    peer_id, peer = attempt.peer_id, attempt.peer
    queue._validate_id(request_id)
    if type(revision) is not int or not 0 <= revision < queue.MAX_REVISION:
        raise ValueError("Invalid fixture revision")
    if type(approval) is not str or not 1 <= len(approval) <= 256:
        raise PermissionError("Explicit independent upload approval required")
    actions = (gates.READ, QUALIFY)
    epoch = _authorize(guardian, actions)
    endpoint = _identity(peer)
    if endpoint != attempt.endpoint:
        raise PermissionError("Synthetic endpoint changed")
    db_identity = _database_identity(db)
    deadline = started + queue.MAX_RUNTIME
    expiry = None

    def stopped():
        return (monotonic() >= deadline or (expiry is not None and time() >= expiry)
                or _cancelled(guardian, epoch, cancelled))

    def check():
        if stopped():
            raise InterruptedError("Fixture upload cancelled, revoked or expired")

    def current():
        queue._require_transaction(db)
        if _database_identity(db) != db_identity:
            raise PermissionError("Seeding plan database changed")
        _check_db_directory(db, directory_fd)
        plan = queue._get(db, request_id)
        if (plan.revision != revision or plan.state is not State.PROPOSED
                or not time() < plan.intent.expires_at <= time() + queue.MAX_PLAN_AGE):
            raise PermissionError("Current proposed fixture plan required")
        return plan

    def transaction(fn):
        return gates._metadata_transaction(guardian, db, actions, fn,
                                           cancelled=stopped, epoch=epoch)

    check()
    with worker_lease(directory_fd), peer:
        peer.setblocking(False)
        plan = transaction(current)
        intent = plan.intent
        expiry = intent.expires_at
        deadline = started + intent.max_runtime_seconds
        expected = fixture_intent(request_id, peer_id, max_upload_bytes=intent.max_upload_bytes,
            max_rate_bytes_per_sec=intent.max_rate_bytes_per_sec,
            max_runtime_seconds=intent.max_runtime_seconds, expires_at=expiry)
        if (intent != expected or intent.max_upload_bytes < intent.content_bytes
                or intent.content_bytes > intent.max_rate_bytes_per_sec * intent.max_runtime_seconds):
            raise PermissionError("Plan is not the exact bounded synthetic profile")
        data, meta = fixture_bytes(), fixture_metainfo()
        manifest = torrent.parse_fixture(meta)
        if (manifest.size != len(data) or sha256(data).hexdigest() != intent.content_sha256
                or sha256(meta).hexdigest() != intent.metainfo_sha256):
            raise PermissionError("Synthetic content mismatch")
        for index in range(len(manifest.hashes)):
            check()
            torrent._verify(manifest, index, data[index*torrent.BLOCK:(index+1)*torrent.BLOCK])
        check()

        scope = approval_scope(intent, revision, attempt)
        key = scope.rsplit(":",1)[1]
        transaction(lambda: ledger.admit(db,current(),key))
        # A new exact one-use token, independent of planning or network approval.
        with guardian.lock:
            if (guardian.epoch != epoch or guardian.policy.evaluate(UPLOAD) != Decision.APPROVAL_REQUIRED
                    or stopped()):
                raise PermissionError("Independent fixture upload approval required")
            guardian.require(UPLOAD, scope=scope, approval=approval)
            check()

        def live():
            if (current() != plan or _identity(peer) != endpoint
                    or peer.gettimeout() != 0.0
                    or guardian.policy.evaluate(UPLOAD) != Decision.APPROVAL_REQUIRED):
                raise PermissionError("Fixture plan, endpoint or upload policy changed")

        # All transmitted bytes (including control headers) are serialized
        # against STOP and plan revision changes. Only nonblocking writes in
        # the short lease; never sleep or wait for a peer under the lease.
        def transmit(chunk, *, payload_offset=None):
            def send():
                live()
                if payload_offset is not None:
                    ledger.check_write(db,plan,key,payload_offset,len(chunk))
                try:
                    count = peer.send(chunk, socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL)
                except BlockingIOError:
                    return None
                if payload_offset is not None and count > 0:
                    ledger.record(db,plan,key,payload_offset,count)
                return count
            return transaction(send)

        def wait_io(read=False):
            while True:
                check()
                readable, writable, _ = select.select([peer] if read else [],
                    [] if read else [peer], [], min(_POLL, max(0, deadline-monotonic())))
                if readable or writable:
                    check()
                    return

        def receive(length):
            buf = bytearray()
            while len(buf) < length:
                wait_io(read=True)
                try:
                    chunk = peer.recv(length-len(buf), socket.MSG_DONTWAIT)
                except BlockingIOError:
                    continue
                if not chunk:
                    raise ConnectionError("Incomplete fixture request")
                buf.extend(chunk)
            return bytes(buf)

        def send_control(message):
            while message:
                wait_io()
                count = transmit(message)
                if count is None:
                    continue
                if count <= 0 or count > len(message):
                    raise ConnectionError("Fixture control write failed")
                message = message[count:]

        sent = 0
        measured = sha256()

        def send_payload(piece):
            nonlocal sent
            if sent + len(piece) > intent.max_upload_bytes:
                raise PermissionError("Fixture upload budget exceeded")
            offset = 0
            while offset < len(piece):
                part = piece[offset:offset+_CHUNK]
                # No accumulated idle credit: pace each <=4 KiB write.
                ready = monotonic() + len(part)/intent.max_rate_bytes_per_sec
                while monotonic() < ready:
                    check()
                    sleep(min(_POLL, max(0, ready-monotonic())))
                wait_io()
                count = transmit(part,payload_offset=sent)
                if count is None:
                    continue
                if not 0 < count <= len(part):
                    raise ConnectionError("Fixture payload write failed")
                sent += count
                measured.update(part[:count])
                offset += count

        hello = _HEADER + manifest.info_hash
        # Reject wrong peer/hash/reserved bits/interest before any response.
        if (receive(68) != hello + peer_id or receive(4) != pack(">I", 1)
                or receive(1) != bytes([2])):
            raise PermissionError("Synthetic peer handshake or interest mismatch")
        send_control(hello + _SENDER)
        pieces = len(manifest.hashes)
        bitfield = ((1 << pieces)-1) << (8-pieces)  # fixed three-piece fixture
        send_control(pack(">IBB", 2, 5, bitfield) + pack(">IB", 1, 1))
        for index in range(pieces):
            piece = data[index*torrent.BLOCK:(index+1)*torrent.BLOCK]
            # Fixed full next-piece request only; reject repeats, invalid ranges,
            # extension frames, and oversize requests before emitting a PIECE.
            if (receive(4) != pack(">I", 13)
                    or receive(13) != pack(">BIII", 6, index, 0, len(piece))):
                raise PermissionError("Unexpected synthetic piece request")
            def reserve():
                live()
                ledger.reserve(db,plan,key,sent,len(piece))
            # Commit reservation before even sending the PIECE header.
            transaction(reserve)
            send_control(pack(">IBII", 9+len(piece), 7, index, 0))
            send_payload(piece)

        def finish():
            live()
            if sent != len(data) or measured.hexdigest() != intent.content_sha256:
                raise RuntimeError("Incomplete fixture upload")
            ledger.finish(db,plan,key)
            return Result(intent.scope(), revision, sent, pieces,
                          measured.hexdigest(), monotonic()-started)

        return transaction(finish)


def guarded_fixture_account(guardian, db, request_id, *, cancelled):
    """Read only; no attempt token or file bytes in returned totals."""
    return gates._metadata_transaction(guardian,db,gates.READ,
        lambda: ledger.account(db,queue._get(db,request_id)),cancelled=cancelled)


def guarded_recover_fixture(guardian, db, directory_fd, request_id, revision, key, *, cancelled):
    """Passive exact-ledger recovery after worker ownership is free."""
    actions = (gates.READ, RECOVER_FIXTURE)
    epoch = _authorize(guardian,actions)
    if type(revision) is not int or not 0 <= revision <= queue.MAX_REVISION:
        raise ValueError("Invalid recovery revision")
    if type(key) is not str or not queue._DIGEST.fullmatch(key):
        raise ValueError("Invalid recovery attempt identity")
    if cancelled():
        raise InterruptedError("Fixture recovery cancelled")
    with worker_lease(directory_fd):
        _check_db_directory(db,directory_fd)
        def recover():
            _check_db_directory(db,directory_fd)
            plan = queue._get(db,request_id)
            if plan.revision != revision:
                raise PermissionError("Stale fixture recovery revision")
            return ledger.recover(db,plan,key)
        return gates._metadata_transaction(guardian,db,actions,recover,
            cancelled=cancelled,epoch=epoch)
