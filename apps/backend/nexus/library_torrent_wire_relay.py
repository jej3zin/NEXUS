"""Offline relay qualification only; no external sockets or Guardian grants."""
from functools import partial
import math
import os
import select
import socket
import time

from .library_torrent_wire_policy import DownloadOnlyWire, NativeFixtureWire, FixtureInbound, verified_prefix

def relay(engine, peer, *, info_hash, cancelled, timeout_seconds=10, max_bytes=1048576):
    """Own and close both distinct, connected anonymous Unix sockets."""
    return _relay(engine, peer, policy_factory=partial(DownloadOnlyWire, info_hash),
                  cancelled=cancelled, timeout_seconds=timeout_seconds, max_bytes=max_bytes)


def relay_native_fixture(engine, peer, *, info_hash, piece_lengths, cancelled,
                         timeout_seconds=10, max_bytes=1048576):
    """Explicit synthetic peer profile; never use with arbitrary network peers."""
    return _relay(engine, peer,
                  policy_factory=partial(NativeFixtureWire, info_hash, piece_lengths),
                  cancelled=cancelled, timeout_seconds=timeout_seconds, max_bytes=max_bytes)


def relay_bound_native_fixture(engine, peer, *, info_hash, piece_lengths, piece_hashes,
                               peer_id, sha256, cancelled, timeout_seconds, max_bytes,
                               prefix=b"", progress=None):
    """Bound synthetic transfer with independently verified inbound data."""
    try:
        retained = verified_prefix(prefix,piece_lengths,piece_hashes)
    except BaseException:
        try:
            engine.close()
        finally:
            peer.close()
        raise
    return _relay(engine, peer,
                  policy_factory=partial(NativeFixtureWire, info_hash, piece_lengths,len(retained)),
                  inbound_factory=partial(FixtureInbound,info_hash,peer_id,piece_lengths,piece_hashes,sha256,prefix),
                  cancelled=cancelled,timeout_seconds=timeout_seconds,max_bytes=max_bytes,progress=progress)


def _relay(engine, peer, *, policy_factory, cancelled, timeout_seconds, max_bytes, inbound_factory=None, progress=None):
    try:
        if (type(timeout_seconds) not in (int, float)
                or not math.isfinite(timeout_seconds)
                or not 0 < timeout_seconds <= 30
                or type(max_bytes) is not int
                or not 0 < max_bytes <= 1048576):
            raise ValueError("limits")
        for s in (engine, peer):
            if (s.getsockopt(socket.SOL_SOCKET, socket.SO_DOMAIN) != socket.AF_UNIX
                    or s.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
                    or s.getsockname() or s.getpeername()):
                raise ValueError("anonymous Unix socket required")
        identities = [(st.st_dev, st.st_ino) for st in
                      (os.fstat(engine.fileno()), os.fstat(peer.fileno()))]
        if identities[0] == identities[1]:
            raise ValueError("distinct endpoints required")
        policy = policy_factory()
        inbound = inbound_factory() if inbound_factory is not None else None
        deadline = time.monotonic() + timeout_seconds
        total = 0
        for s in (engine, peer):
            s.setblocking(False)
        def check():
            if cancelled():
                raise InterruptedError("relay cancelled")
            if time.monotonic() >= deadline:
                raise TimeoutError("relay deadline")
        pending = {engine: bytearray(), peer: bytearray()}
        opposite = {engine: peer, peer: engine}
        limit = 65536
        eof = False
        published = 0
        while True:
            check()
            if eof and not any(pending.values()):
                return inbound.finish() if inbound is not None else None
            readers = [] if eof else [
                s for s in (engine, peer)
                if len(pending[opposite[s]]) <= limit - 32768
            ]
            writers = [s for s in (engine, peer) if pending[s]]
            readable, writable, _ = select.select(readers, writers, [], .05)
            for src in readable:
                check()
                try:
                    chunk = src.recv(8192)
                except BlockingIOError:
                    continue
                if not chunk:
                    if src is peer:
                        raise ConnectionError("peer disconnected")
                    policy.finish()
                    eof = True
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("relay budget")
                outgoing = (policy.feed(chunk) if src is engine else
                            inbound.feed(chunk) if inbound is not None else chunk)
                if src is peer and inbound is not None and progress is not None:
                    candidate = inbound.contiguous_prefix()
                    if len(candidate) > published:
                        check()
                        progress(candidate)
                        published = len(candidate)
                dst = opposite[src]
                if len(pending[dst]) + len(outgoing) > limit:
                    raise ValueError("relay queue budget")
                pending[dst].extend(outgoing)
            for dst in writable:
                check()
                try:
                    n = dst.send(pending[dst])
                except BlockingIOError:
                    continue
                if n <= 0:
                    raise ConnectionError("relay write")
                del pending[dst][:n]
    finally:
        try:
            engine.close()
        finally:
            peer.close()
