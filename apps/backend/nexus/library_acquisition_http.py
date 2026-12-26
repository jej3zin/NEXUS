"""Bounded loopback HTTP(S) qualification. No public network or disk integration."""
from dataclasses import dataclass
import errno
import hashlib
import json
import re
import select
import socket
import ssl
from time import monotonic

from . import library_acquisition_queue as queue
from .library_acquisition_guardian import _check_db_directory, _transaction
from .library_acquisition_state import State
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_worker import worker_lease

QUALIFY = "library.acquisition.http.qualify"
MAX_FIXTURE = 1024 * 1024
MAX_HEADERS = 16 * 1024
MAX_CA = 64 * 1024
_IO = 64 * 1024
_HOST = "127.0.0.1"
_PATH = re.compile(r"/[A-Za-z0-9._~/\-]+", re.ASCII)
_ETAG = re.compile(r'"[A-Za-z0-9._~:\-]{1,128}"', re.ASCII)
_FIELD = re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_LENGTH = re.compile(rb"0|[1-9][0-9]{0,15}")


def _digest(record):
    return hashlib.sha256(json.dumps(record, ensure_ascii=True,
                      separators=(",", ":")).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Source:
    protocol: queue.Protocol
    port: int
    path: str
    size: int
    sha256: str
    etag: str

    def __post_init__(self):
        if (not isinstance(self.protocol, queue.Protocol)
                or self.protocol not in (queue.Protocol.HTTP, queue.Protocol.HTTPS)
                or type(self.port) is not int or not 1024 <= self.port <= 65535
                or type(self.path) is not str or len(self.path) > 1024
                or not _PATH.fullmatch(self.path)
                or any(p in ("", ".", "..") for p in self.path[1:].split("/"))
                or type(self.size) is not int or not 0 <= self.size <= MAX_FIXTURE
                or type(self.sha256) is not str or not queue._DIGEST.fullmatch(self.sha256)
                or type(self.etag) is not str or not _ETAG.fullmatch(self.etag)):
            raise ValueError("Invalid HTTP qualification source")

    @property
    def digest(self):
        return _digest(["loopback-source-v1", self.protocol.value, _HOST, self.port,
                        self.path, self.size, self.sha256, self.etag])


@dataclass(frozen=True)
class Policy:
    source_digest: str
    max_bytes: int
    timeout_seconds: int
    ca_sha256: str | None = None

    def __post_init__(self):
        if (type(self.source_digest) is not str or not queue._DIGEST.fullmatch(self.source_digest)
                or type(self.max_bytes) is not int or not 1 <= self.max_bytes <= MAX_FIXTURE
                or type(self.timeout_seconds) is not int or not 1 <= self.timeout_seconds <= 30
                or (self.ca_sha256 is not None and (type(self.ca_sha256) is not str
                        or not queue._DIGEST.fullmatch(self.ca_sha256)))):
            raise ValueError("Invalid HTTP qualification policy")

    @property
    def digest(self):
        return _digest(["loopback-policy-v1", self.source_digest, self.max_bytes,
                        self.timeout_seconds, self.ca_sha256])


@dataclass(frozen=True)
class VerifiedFixture:
    data: bytes
    sha256: str
    etag: str
    status: int


def _tls(source, policy, ca_pem):
    if source.protocol is queue.Protocol.HTTP:
        if ca_pem is not None or policy.ca_sha256 is not None:
            raise ValueError("Unexpected trust anchor for HTTP")
        return None
    if (type(ca_pem) is not str or not 1 <= len(ca_pem) <= MAX_CA
            or policy.ca_sha256 is None
            or hashlib.sha256(ca_pem.encode("ascii")).hexdigest() != policy.ca_sha256):
        raise PermissionError("HTTPS trust anchor not bound to policy")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cadata=ca_pem)
    return context


class _Wire:
    def __init__(self, sock, check):
        self.sock = sock
        self.check = check

    def wait(self, reading):
        while True:
            remaining = self.check()
            ready = select.select([self.sock] if reading else [],
                                  [] if reading else [self.sock], [], min(.05, remaining))
            if ready[0] or ready[1]:
                self.check()
                return

    def call(self, operation):
        while True:
            self.check()
            try:
                result = operation()
            except ssl.SSLWantReadError:
                self.wait(True)
            except ssl.SSLWantWriteError:
                self.wait(False)
            except BlockingIOError:
                raise
            else:
                self.check()
                return result

    def send(self, data):
        view = memoryview(data)
        while view:
            try:
                size = self.call(lambda: self.sock.send(view))
            except BlockingIOError:
                self.wait(False)
                continue
            if size <= 0:
                raise OSError("Incomplete HTTP request")
            view = view[size:]

    def recv(self, size):
        while True:
            try:
                return self.call(lambda: self.sock.recv(size))
            except BlockingIOError:
                self.wait(True)


def _response(wire, source, offset):
    pending = bytearray()
    while True:
        split = pending.find(b"\r\n\r\n")
        if split >= 0:
            if split + 4 > MAX_HEADERS:
                raise ValueError("HTTP header budget exceeded")
            break
        if len(pending) >= MAX_HEADERS:
            raise ValueError("HTTP header budget exceeded")
        chunk = wire.recv(min(4096, MAX_HEADERS-len(pending)))
        if not chunk:
            raise ValueError("Incomplete HTTP headers")
        pending.extend(chunk)
    lines = bytes(pending[:split]).split(b"\r\n")
    status = 206 if offset else 200
    if not re.fullmatch(rb"HTTP/1\.1 " + str(status).encode() + rb" [\x20-\x7e]*", lines[0]):
        raise ValueError("Unexpected HTTP response status")
    fields = {}
    for line in lines[1:]:
        name, separator, value = line.partition(b":")
        name = name.lower()
        if (not separator or not _FIELD.fullmatch(name) or name in fields
                or any(c < 32 or c > 126 for c in value)):
            raise ValueError("Invalid or duplicate HTTP header")
        fields[name] = value.strip(b" ")
    if (b"transfer-encoding" in fields or b"trailer" in fields
            or fields.get(b"content-encoding", b"identity").lower() != b"identity"
            or fields.get(b"content-type", b"").lower().startswith(b"multipart/byteranges")):
        raise ValueError("Unsupported HTTP framing or encoding")
    length = fields.get(b"content-length", b"")
    if not _LENGTH.fullmatch(length) or int(length) != source.size-offset:
        raise ValueError("HTTP response size mismatch")
    if fields.get(b"etag") != source.etag.encode("ascii"):
        raise ValueError("HTTP entity validator changed")
    if offset:
        expected = f"bytes {offset}-{source.size-1}/{source.size}".encode()
        if fields.get(b"content-range") != expected:
            raise ValueError("HTTP range mismatch")
    elif b"content-range" in fields:
        raise ValueError("Unexpected HTTP range")
    return status, bytes(pending[split+4:])


def _fetch(source, prefix, context, check):
    check()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setblocking(False)
        wire = _Wire(sock, check)
        code = sock.connect_ex((_HOST, source.port))
        if code not in (0, errno.EISCONN):
            if code not in (errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY, errno.EINTR):
                raise OSError(code, "HTTP fixture connection failed")
            wire.wait(False)
            code = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
            if code:
                raise OSError(code, "HTTP fixture connection failed")
        if sock.getpeername() != (_HOST, source.port):
            raise PermissionError("HTTP fixture peer mismatch")
        if context is not None:
            check()
            sock = context.wrap_socket(sock, server_hostname=_HOST,
                                      do_handshake_on_connect=False, suppress_ragged_eofs=False)
            wire = _Wire(sock, check)
            wire.call(sock.do_handshake)
        offset = len(prefix)
        request = (f"GET {source.path} HTTP/1.1\r\nHost: {_HOST}:{source.port}\r\n"
                   "Connection: close\r\nAccept-Encoding: identity\r\n")
        if offset:
            request += f"Range: bytes={offset}-\r\nIf-Range: {source.etag}\r\n"
        wire.send((request + "\r\n").encode("ascii"))
        status, initial = _response(wire, source, offset)
        data = bytearray(prefix)
        data.extend(initial)
        if len(data) > source.size:
            raise ValueError("HTTP response exceeds expected size")
        while len(data) < source.size:
            chunk = wire.recv(min(_IO, source.size-len(data)))
            if not chunk:
                raise ValueError("HTTP response truncated")
            data.extend(chunk)
        # Qualification servers must close; reject excess bytes or indefinite
        # keep-alive rather than treating Content-Length alone as completion.
        if wire.recv(1):
            raise ValueError("Unexpected trailing HTTP bytes")
        check()
        digest = hashlib.sha256(data).hexdigest()
        if digest != source.sha256:
            raise ValueError("HTTP fixture digest mismatch")
        return VerifiedFixture(bytes(data), digest, source.etag, status)
    finally:
        sock.close()


def guarded_fetch_fixture(guardian, db, db_directory_fd, request_id, revision, *,
                          source, policy, cancelled, prefix=b"", prefix_sha256=None,
                          ca_pem=None):
    """Qualify one immutable loopback response, with no queue or disk publication.

    Records are supplied by the trusted controller and must match the queued
    digests. Prefix input is a synthetic qualification fixture, not a validated
    durable partial receipt. No public route, network grant, or START added.
    """
    queue._validate_id(request_id)
    if (type(source) is not Source or type(policy) is not Policy
            or policy.source_digest != source.digest or source.size > policy.max_bytes
            or type(revision) is not int or not 0 <= revision <= queue.MAX_REVISION
            or type(prefix) is not bytes or len(prefix) > policy.max_bytes
            or (prefix and len(prefix) >= source.size)):
        raise ValueError("Invalid HTTP qualification request")
    if prefix:
        if (type(prefix_sha256) is not str
                or hashlib.sha256(prefix).hexdigest() != prefix_sha256):
            raise ValueError("HTTP fixture prefix digest mismatch")
    elif prefix_sha256 is not None:
        raise ValueError("Unexpected HTTP fixture prefix digest")
    epoch = _authorize(guardian, (QUALIFY,))
    deadline = monotonic() + policy.timeout_seconds

    def stopped():
        return cancelled() or monotonic() >= deadline

    def check():
        remaining = deadline-monotonic()
        if remaining <= 0:
            raise TimeoutError("HTTP qualification deadline exceeded")
        if _cancelled(guardian, epoch, cancelled):
            raise InterruptedError("HTTP qualification interrupted")
        return remaining

    def metadata():
        queue._require_transaction(db)
        job = queue._get(db, request_id)
        if (job.state is not State.TRANSFERRING or job.revision != revision
                or job.protocol is not source.protocol or job.source_digest != source.digest
                or job.policy_digest != policy.digest or job.max_bytes != policy.max_bytes):
            raise PermissionError("HTTP qualification job binding mismatch")
        return job

    check()
    with worker_lease(db_directory_fd):
        _check_db_directory(db, db_directory_fd)
        original = _transaction(guardian, db, QUALIFY, metadata, cancelled=stopped, epoch=epoch)
        context = _tls(source, policy, ca_pem)
        result = _fetch(source, prefix, context, check)

        def finish():
            if metadata() != original:
                raise PermissionError("HTTP qualification job changed")
            return result

        return _transaction(guardian, db, QUALIFY, finish, cancelled=stopped, epoch=epoch)
