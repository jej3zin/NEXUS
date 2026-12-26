"""Offline relay qualification only; no external sockets or Guardian grants."""
import os
import select
import socket
import time

from .library_torrent_wire_policy import DownloadOnlyWire

def relay(engine, peer, *, info_hash, cancelled, timeout_seconds=10, max_bytes=1048576):
    """Own and close both distinct, connected anonymous Unix sockets."""
    try:
        if not 0 < timeout_seconds <= 30 or not 0 < max_bytes <= 1048576:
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
        policy = DownloadOnlyWire(info_hash)
        deadline = time.monotonic() + timeout_seconds
        total = 0
        for s in (engine, peer):
            s.setblocking(False)
        def check():
            if cancelled():
                raise InterruptedError("relay cancelled")
            if time.monotonic() >= deadline:
                raise TimeoutError("relay deadline")
        while True:
            check()
            readable, _, _ = select.select([engine, peer], [], [], .05)
            for src in readable:
                check()
                try:
                    chunk = src.recv(8192)
                except BlockingIOError:
                    continue
                if not chunk:
                    if src is engine:
                        policy.finish()
                    return
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("relay budget")
                outgoing = policy.feed(chunk) if src is engine else chunk
                dst = peer if src is engine else engine
                pending = memoryview(outgoing)
                while pending:
                    check()
                    _, writable, _ = select.select([], [dst], [], .05)
                    if writable:
                        check()
                        try:
                            n = dst.send(pending)
                        except BlockingIOError:
                            continue
                        if n <= 0:
                            raise ConnectionError("relay write")
                        pending = pending[n:]
    finally:
        try:
            engine.close()
        finally:
            peer.close()
