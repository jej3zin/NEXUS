#!/usr/bin/env python3
"""R5e R12: paired native upload challenge, isolated synthetic content only.

No production networking or permission changes. The unfiltered control reaches
only the synthetic requester on an anonymous Unix socket in a fresh loopback-only
network namespace. Both positive controls must deliver exact fixture bytes;
both mediated challenges must observe the same native payload before the relay,
a typed rejection at the relay, and EOF without any payload at the requester.
"""
import errno
import hashlib
import os
import socket
import struct
import tempfile
import threading
import time
from pathlib import Path

from qualify_library_torrent_relay import (
    DATA, PIECES, PIECE_SIZE, TIMEOUT, bridge, check_namespace,
    fixture_info, native_settings, packet, receive,
)
from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_quarantine_worker import worker_lease
from nexus.library_torrent_relay_guardian import QUALIFY, guarded_native_fixture_relay
from nexus.library_torrent_wire_policy import HANDSHAKE, MAX_FRAME, WireUploadRejected

REQUEST = struct.pack(">III", 0, 0, PIECE_SIZE)
PAYLOAD = struct.pack(">II", 0, 0) + PIECES[0]
BUDGET = 1048576


class EngineTrace:
    """Bounded passive observation, not a filter or proof of production isolation."""
    def __init__(self, info_hash):
        self.info_hash = info_hash
        self.buffer = bytearray()
        self.hello = False
        self.unchoked = threading.Event()
        self.pieces = 0
        self.total = 0

    def feed(self, chunk):
        self.total += len(chunk)
        if self.total > BUDGET:
            raise ValueError("Raw observation budget")
        self.buffer.extend(chunk)
        if not self.hello:
            if len(self.buffer) < 68:
                return
            hello = self.buffer[:68]
            if hello[:20] != HANDSHAKE or hello[28:48] != self.info_hash:
                raise ValueError("Raw handshake mismatch")
            del self.buffer[:68]
            self.hello = True
        while len(self.buffer) >= 4:
            size = struct.unpack_from(">I", self.buffer)[0]
            if size > MAX_FRAME:
                raise ValueError("Raw frame budget")
            if len(self.buffer) < size + 4:
                return
            message = bytes(self.buffer[4:size+4])
            del self.buffer[:size+4]
            if message == b"\x01":
                self.unchoked.set()
            elif message == b"\x00":
                self.unchoked.clear()
            elif message[:1] == b"\x07":
                if message[1:] != PAYLOAD:
                    raise ValueError("Unexpected raw payload")
                self.pieces += 1
                if self.pieces != 1:
                    raise ValueError("Duplicate raw payload")


def reader(sock, deadline):
    """Read framed messages. Truncated payload or EOF mid-frame is a failure."""
    total = 0
    while time.monotonic() < deadline:
        sock.settimeout(max(.01, deadline - time.monotonic()))
        header = receive(sock, 4, eof=True)
        if header is None:
            return
        size = struct.unpack(">I", header)[0]
        total += size + 4
        if size > MAX_FRAME or total > BUDGET:
            raise ValueError("Requester budget")
        if size:
            message = receive(sock, size)
            yield message
    raise TimeoutError("Requester deadline")


def challenge(sock, trace, info_hash, *, mediated, deadline):
    sock.settimeout(max(.01, deadline - time.monotonic()))
    hello = receive(sock, 68)
    if hello[:20] != HANDSHAKE or hello[28:48] != info_hash:
        raise ValueError("Requester handshake mismatch")
    if mediated and hello[20:28] != bytes(8):
        raise ValueError("Advertised native capabilities leaked")
    sock.sendall(HANDSHAKE + bytes(8) + info_hash + b"-NX0002-" + b"1" * 12)
    # This peer owns no pieces, so it cannot feed or change the host's data.
    sock.sendall(packet(5, bytes((len(PIECES) + 7) // 8)) + packet(2))
    # Deliberately use the local passive observation of native UNCHOKE, because
    # the relay suppresses that frame. Do not issue a request while choked.
    if not trace.unchoked.wait(max(0, deadline - time.monotonic())):
        raise TimeoutError("Native engine never unchoked the interested requester")
    sock.sendall(packet(6, REQUEST))
    delivered = 0
    for message in reader(sock, deadline):
        if message[:1] == b"\x07":
            if mediated:
                raise AssertionError("PIECE payload escaped the relay")
            if message[1:] != PAYLOAD:
                raise ValueError("Positive control payload mismatch")
            delivered += len(message) - 9
            return delivered
        if mediated and message[0] in (1, 4, 5):
            raise AssertionError("Suppressed control escaped the relay")
        if message[0] not in (0, 1, 2, 3, 4, 5):
            raise ValueError("Unexpected requester message")
    if not mediated:
        raise RuntimeError("Positive control disconnected before delivering payload")
    return delivered


def exercise_transport(root, info_hash, *, mediated, connect, disconnect,
                       timeout=TIMEOUT):
    """Same single-connection topology, with the independent relay toggled only
    inside this synthetic experiment. Never invoke with arbitrary peer data.
    """
    trace = EngineTrace(info_hash)
    errors, threads, sockets = [], [], []
    stop = threading.Event()
    deadline = time.monotonic() + timeout
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    guardian = None

    def pair():
        endpoints = socket.socketpair()
        sockets.extend(endpoints)
        return endpoints

    def start(name, target, *args, **kwargs):
        def run():
            try:
                target(*args, **kwargs)
            except Exception as exc:
                errors.append((name, exc))
        thread = threading.Thread(target=run, daemon=True)
        threads.append(thread)
        thread.start()

    try:
        a, engine = pair()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sockets.append(listener)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        endpoint = listener.getsockname()
        if mediated:
            requester, peer = pair()
            guardian = RuntimeGuardian(root / "guardian.sqlite",
                                       Policy(allowed=frozenset({QUALIFY})))
            start("relay", guarded_native_fixture_relay, guardian, fd, engine, peer,
                  info_hash=info_hash, piece_lengths=tuple(map(len, PIECES)),
                  cancelled=stop.is_set, timeout_seconds=timeout)
        else:
            # This is the sole positive-control peer; no external endpoint.
            requester = engine
        start("bridge", bridge, listener, a, deadline, observe_engine=trace.feed)
        connect(endpoint)
        delivered = challenge(requester, trace, info_hash, mediated=mediated,
                              deadline=deadline)
        # Permit orderly EOF in both directions after the observed outcome.
        requester.shutdown(socket.SHUT_WR)
        disconnect()
        for thread in threads:
            thread.join(max(.1, deadline - time.monotonic() + 1))
        if any(thread.is_alive() for thread in threads):
            raise TimeoutError("Fixture workers did not stop")
        if trace.pieces != 1 or trace.buffer:
            raise AssertionError("Exact raw native upload not observed")
        if mediated:
            rejections = [exc for name, exc in errors if name == "relay"]
            if len(rejections) != 1 or not isinstance(rejections[0], WireUploadRejected):
                raise AssertionError(f"Expected typed relay rejection: {errors}")
            # A verified relay rejection closes its socket immediately; a
            # bridge half-close can subsequently report a disconnected peer.
            ancillary = [(name, exc) for name, exc in errors if name != "relay"]
            if any(name != "bridge" or not isinstance(exc, OSError)
                   or exc.errno not in (errno.EPIPE, errno.ECONNRESET, errno.ENOTCONN)
                   for name, exc in ancillary):
                raise RuntimeError(f"Unexpected bridge failure: {ancillary}")
            if delivered != 0 or not guardian.audit(action=QUALIFY, decision="allow"):
                raise AssertionError("Payload delivery or Guardian audit mismatch")
            with worker_lease(fd):
                pass
        elif errors or delivered != PIECE_SIZE:
            raise AssertionError(f"Positive control failed: {errors}")
        return delivered
    finally:
        stop.set()
        try:
            disconnect()
        finally:
            for sock in sockets:
                sock.close()
            for thread in threads:
                thread.join(2)
            os.close(fd)


def run_native_case(lt, root, *, complete, mediated):
    root.mkdir(mode=0o700)
    content = DATA if complete else PIECES[0] + bytes(len(DATA) - PIECE_SIZE)
    path = root / "fixture.bin"
    path.write_bytes(content)
    info, info_hash = fixture_info(lt)
    settings = {**native_settings(), "unchoke_slots_limit": 8,
                "num_optimistic_unchoke_slots": 1, "active_seeds": 1,
                "active_downloads": 1, "seeding_outgoing_connections": True}
    session = lt.session(settings)
    target = None
    try:
        actual = session.get_settings()
        if any(actual[key] != value for key, value in settings.items()):
            raise RuntimeError("Native settings mismatch")
        p = lt.add_torrent_params()
        p.ti = info
        p.save_path = str(root)
        f = lt.torrent_flags
        p.flags = ((p.flags | f.disable_dht | f.disable_lsd | f.disable_pex)
                   & ~(f.paused | f.auto_managed | f.seed_mode | f.upload_mode | f.no_verify_files))
        target = session.add_torrent(p)
        expected = [complete or index == 0 for index in range(len(PIECES))]
        deadline = time.monotonic() + TIMEOUT
        while True:
            status = target.status()
            have = [target.have_piece(index) for index in range(len(PIECES))]
            # Documented state values: downloading=3; seeding=5.
            if (have == expected and bool(status.is_seeding) == complete
                    and int(status.state) == (5 if complete else 3)):
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Native verified availability mismatch: {have}")
            time.sleep(.05)
        def disconnect():
            target.pause()
            session.pause()
        delivered = exercise_transport(root, info_hash, mediated=mediated,
                                       connect=target.connect_peer, disconnect=disconnect)
        if path.read_bytes() != content:
            raise AssertionError("Original fixture modified")
        if [target.have_piece(index) for index in range(len(PIECES))] != expected:
            raise AssertionError("Native verified availability changed")
        return delivered
    finally:
        session.pause()
        if target is not None:
            session.remove_torrent(target)


def main():
    check_namespace()
    import libtorrent as lt
    with tempfile.TemporaryDirectory(prefix="nexus-native-upload-") as tmp:
        root = Path(tmp)
        for complete in (False, True):
            label = "complete" if complete else "partial"
            count = run_native_case(lt, root / (label + "-control"),
                                    complete=complete, mediated=False)
            print(f"PASS: {label} positive control delivered {count} bytes", flush=True)
            count = run_native_case(lt, root / (label + "-guarded"),
                                    complete=complete, mediated=True)
            print(f"PASS: {label} native PIECE rejected; peer received {count} bytes", flush=True)
    print("SHA-256 of challenged synthetic piece:", hashlib.sha256(PIECES[0]).hexdigest())
    print("NOTE: resume and production topology remain unqualified")
    print("=== R5e R12 NATIVE UPLOAD CONTROL PASS ===")


if __name__ == "__main__":
    main()
