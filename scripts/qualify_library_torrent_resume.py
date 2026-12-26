#!/usr/bin/env python3
"""R5e R13: interrupted synthetic acquisition and disk-verified resume.

All traffic is a single loopback TCP connection to the Guardian-gated Unix
relay in a fresh loopback-only namespace. No fast-resume blob is trusted: a new
native session rechecks persisted pieces against v1 metainfo before connecting.
No external data, peers or production permissions are used.
"""
import errno
import gc
import hashlib
import os
import socket
import struct
import tempfile
import threading
import time
from pathlib import Path

from qualify_library_torrent_relay import (
    DATA, PIECES, PIECE_SIZE, TIMEOUT, bridge, check_namespace, fixture_info,
    native_settings, packet, receive,
)
from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_quarantine_worker import worker_lease
from nexus.library_torrent_relay_guardian import QUALIFY, guarded_native_fixture_relay
from nexus.library_torrent_wire_policy import HANDSHAKE

FIRST = frozenset((0, 1))
MISSING = frozenset(range(len(PIECES))) - FIRST
BUDGET = 1048576


class PieceLedger:
    """Record exact outgoing fixture ranges and reject duplicates/gaps."""
    def __init__(self, allowed):
        self.allowed = frozenset(allowed)
        self.ranges = {}
        self.total = 0

    def add(self, index, offset, length):
        if (index not in self.allowed or not 0 <= offset < len(PIECES[index])
                or not 1 <= length <= len(PIECES[index]) - offset):
            raise ValueError("Unexpected fixture payload range")
        ranges = self.ranges.setdefault(index, [])
        end = offset + length
        if any(offset < stop and start < end for start, stop in ranges):
            raise ValueError("Duplicate fixture payload range")
        ranges.append((offset, end))
        self.total += length

    def verify(self):
        if set(self.ranges) != self.allowed:
            raise AssertionError("Missing fixture pieces")
        for index, ranges in self.ranges.items():
            cursor = 0
            for start, end in sorted(ranges):
                if start != cursor:
                    raise AssertionError("Gap in fixture payload")
                cursor = end
            if cursor != len(PIECES[index]):
                raise AssertionError("Incomplete fixture piece")
        return self.total


class ResumeSource:
    """Advertise all pieces, but hold missing-piece requests in phase one."""
    def __init__(self, interrupt):
        self.interrupt = interrupt
        self.ledger = PieceLedger(FIRST if interrupt else MISSING)
        self.stalled = threading.Event()
        self.eof = threading.Event()

    def serve(self, sock, info_hash, deadline):
        total = 0
        with sock:
            sock.settimeout(max(.01, deadline - time.monotonic()))
            hello = receive(sock, 68)
            if hello[:48] != HANDSHAKE + bytes(8) + info_hash:
                raise ValueError("Invalid normalized handshake")
            sock.sendall(HANDSHAKE + bytes(8) + info_hash + b"-NX0003-" + b"2" * 12)
            # This fixture has four 16 KiB pieces; all are offered in both phases.
            sock.sendall(packet(5, b"\xf0"))
            interested = False
            while time.monotonic() < deadline:
                sock.settimeout(max(.01, deadline - time.monotonic()))
                header = receive(sock, 4, eof=True)
                if header is None:
                    self.eof.set()
                    return
                size = struct.unpack(">I", header)[0]
                total += size + 4
                if size not in (0, 1, 13) or total > BUDGET:
                    raise ValueError("Unexpected source message size")
                if not size:
                    continue
                msg = receive(sock, size)
                kind = msg[0]
                if kind == 2 and size == 1:
                    interested = True
                    sock.sendall(packet(1))
                elif kind == 3 and size == 1:
                    interested = False
                elif kind == 0 and size == 1:
                    pass
                elif kind in (6, 8) and size == 13:
                    index, offset, length = struct.unpack(">III", msg[1:])
                    if (index >= len(PIECES) or not 1 <= length <= PIECE_SIZE
                            or offset + length > len(PIECES[index])):
                        raise ValueError("Invalid source request")
                    if kind == 8:
                        continue
                    if not interested:
                        raise ValueError("Request before interest")
                    if self.interrupt and index in MISSING:
                        # Keep a real request outstanding, without sending bytes.
                        self.stalled.set()
                        continue
                    self.ledger.add(index, offset, length)
                    sock.sendall(packet(7, struct.pack(">II", index, offset)
                                        + PIECES[index][offset:offset+length]))
                else:
                    raise ValueError("Forbidden message reached synthetic source")
            raise TimeoutError("Source deadline")


def assert_stopped_denies(guardian, fd, info_hash):
    """A new fixture connection may not reuse authorization from a stopped epoch."""
    denies_before = len(guardian.audit(action=QUALIFY, decision="deny"))
    a, engine = socket.socketpair()
    b, peer = socket.socketpair()
    with a, b, engine, peer:
        a.settimeout(2)
        b.settimeout(2)
        try:
            guarded_native_fixture_relay(
                guardian, fd, engine, peer, info_hash=info_hash,
                piece_lengths=tuple(map(len, PIECES)), cancelled=lambda: False)
        except PermissionError:
            pass
        else:
            raise AssertionError("Stopped Guardian admitted a new relay")
        if a.recv(1) != b"" or b.recv(1) != b"":
            raise AssertionError("Denied relay leaked data")
        if len(guardian.audit(action=QUALIFY, decision="deny")) <= denies_before:
            raise AssertionError("Denied authorization not audited")


def exercise_phase(guardian, fd, info_hash, *, interrupt, connect, ready,
                   disconnect, timeout=TIMEOUT):
    """Same topology in both phases; Guardian cancellation is the only phase-one
    stop mechanism. Engine callbacks are trusted fixture-only controls.
    """
    source = ResumeSource(interrupt)
    stop = threading.Event()
    sockets, threads, errors = [], {}, []
    deadline = time.monotonic() + timeout
    revoked = False
    epoch_before = guardian.epoch
    allows_before = len(guardian.audit(action=QUALIFY, decision="allow"))

    def pair():
        endpoints = socket.socketpair()
        sockets.extend(endpoints)
        return endpoints

    def start(name, function, *args, **kwargs):
        def run():
            try:
                function(*args, **kwargs)
            except Exception as exc:
                errors.append((name, exc))
        thread = threading.Thread(target=run, daemon=True)
        threads[name] = thread
        thread.start()

    try:
        a, engine = pair()
        b, peer = pair()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sockets.append(listener)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        endpoint = listener.getsockname()
        start("source", source.serve, b, info_hash, deadline)
        start("relay", guarded_native_fixture_relay, guardian, fd, engine, peer,
              info_hash=info_hash, piece_lengths=tuple(map(len, PIECES)),
              cancelled=stop.is_set, timeout_seconds=timeout)
        start("bridge", bridge, listener, a, deadline)
        connect(endpoint)
        while True:
            if errors:
                raise RuntimeError(f"Fixture workers failed before completion: {errors}")
            if interrupt and (not threads["relay"].is_alive() or source.eof.is_set()):
                raise AssertionError("Connection ended before Guardian revocation")
            if ready() and (not interrupt or source.stalled.is_set()):
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("Fixture phase incomplete")
            time.sleep(.02)
        if interrupt:
            guardian.set_stopped(True)
            revoked = True
            # Do not pause/disconnect the engine until Guardian has closed both
            # relay ends and the source has observed EOF.
            for name in ("relay", "source"):
                threads[name].join(min(3, max(.01, deadline - time.monotonic())))
                if threads[name].is_alive():
                    raise TimeoutError("Guardian did not close relay promptly")
            if not source.eof.is_set():
                raise AssertionError("Source did not observe cancellation EOF")
        disconnect()
        for thread in threads.values():
            thread.join(max(.1, deadline - time.monotonic() + 1))
        if any(t.is_alive() for t in threads.values()):
            raise TimeoutError("Fixture transport workers did not stop")
        if interrupt:
            rejections = [exc for name, exc in errors if name == "relay"]
            if (not revoked or not guardian.status()["stopped"] or guardian.epoch <= epoch_before
                    or len(rejections) != 1 or not isinstance(rejections[0], InterruptedError)):
                raise AssertionError(f"Expected Guardian interruption: {errors}")
            incidental = [(name, exc) for name, exc in errors if name != "relay"]
            if any(name != "bridge" or not isinstance(exc, OSError)
                   or exc.errno not in (errno.EPIPE, errno.ECONNRESET, errno.ENOTCONN)
                   for name, exc in incidental):
                raise RuntimeError(f"Unexpected cancellation failure: {incidental}")
        elif errors or not source.eof.is_set():
            raise RuntimeError(f"Completion/teardown failed: {errors}")
        if len(guardian.audit(action=QUALIFY, decision="allow")) <= allows_before:
            raise AssertionError("Fresh Guardian authorization was not audited")
        with worker_lease(fd):
            pass
        return source.ledger.verify()
    finally:
        stop.set()
        try:
            disconnect()
        finally:
            for sock in sockets:
                sock.close()
            for thread in threads.values():
                thread.join(2)


def disk_verified(path):
    """Count only whole pieces matching the authenticated fixture metainfo."""
    data = path.read_bytes()
    return frozenset(i for i, expected in enumerate(PIECES)
                     if len(data[i*PIECE_SIZE:(i+1)*PIECE_SIZE]) == len(expected)
                     and hashlib.sha1(data[i*PIECE_SIZE:(i+1)*PIECE_SIZE]).digest()
                     == hashlib.sha1(expected).digest())


def run_native_phase(lt, dst, guardian, fd, *, interrupt):
    info, info_hash = fixture_info(lt)
    settings = native_settings()
    session = lt.session(settings)
    target = None
    try:
        actual = session.get_settings()
        if any(actual[key] != value for key, value in settings.items()):
            raise RuntimeError("Native settings mismatch")
        p = lt.add_torrent_params()
        p.ti = info
        p.save_path = str(dst)
        f = lt.torrent_flags
        p.flags = ((p.flags | f.disable_dht | f.disable_lsd | f.disable_pex)
                   & ~(f.paused | f.auto_managed | f.seed_mode |
                       f.upload_mode | f.no_verify_files))
        if interrupt:
            # All pieces remain wanted, ensuring an outstanding request after
            # the first two are verified. Prefer the first two.
            p.piece_priorities = [7, 7, 1, 1]
        target = session.add_torrent(p)
        def pieces():
            return frozenset(i for i in range(len(PIECES)) if target.have_piece(i))
        expected_before = frozenset() if interrupt else FIRST
        deadline = time.monotonic() + TIMEOUT
        while int(target.status().state) != 3 or pieces() != expected_before:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Native pre-connection verification mismatch: {pieces()}")
            time.sleep(.05)

        def ready():
            expected = FIRST if interrupt else frozenset(range(len(PIECES)))
            found = pieces()
            if interrupt and found - FIRST:
                raise AssertionError("Unexpected download before revocation")
            return found == expected and bool(target.status().is_seeding) == (not interrupt)

        def disconnect():
            target.pause()
            session.pause()

        transferred = exercise_phase(guardian, fd, info_hash, interrupt=interrupt,
                                     connect=target.connect_peer, ready=ready,
                                     disconnect=disconnect)
        return transferred
    finally:
        session.pause()
        if target is not None:
            session.remove_torrent(target)
        # No session or handle reference crosses into the next phase. Closing
        # the session joins disk workers; the independent disk recheck follows.
        del target, session
        gc.collect()


def main():
    check_namespace()
    import libtorrent as lt
    _, info_hash = fixture_info(lt)
    with tempfile.TemporaryDirectory(prefix="nexus-native-resume-") as tmp:
        root = Path(tmp)
        dst = root / "destination"
        dst.mkdir(mode=0o700)
        guardian = RuntimeGuardian(root / "guardian.sqlite", Policy(allowed=frozenset(
            {QUALIFY, "guardian.stop", "guardian.resume"})))
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        path = dst / "fixture.bin"
        try:
            before = run_native_phase(lt, dst, guardian, fd, interrupt=True)
            if before != 2 * PIECE_SIZE or disk_verified(path) != FIRST:
                raise AssertionError("Partial disk contents were not preserved")
            print(f"PASS: Guardian stopped active relay; {before} verified bytes preserved", flush=True)
            assert_stopped_denies(guardian, fd, info_hash)
            print("PASS: stopped Guardian denied new relay", flush=True)
            guardian.set_stopped(False)
            after = run_native_phase(lt, dst, guardian, fd, interrupt=False)
            if after != 2 * PIECE_SIZE or path.read_bytes() != DATA:
                raise AssertionError("Resumed data integrity mismatch")
            print(f"PASS: fresh session rechecked disk and received only {after} missing bytes", flush=True)
            print("SHA-256:", hashlib.sha256(path.read_bytes()).hexdigest())
            print("PASS: both relay leases released; all transport workers terminated")
            print("NOTE: graceful cancellation and rechecked resume; crash recovery and production isolation not qualified")
            print("=== R5e R13 NATIVE RESUME PASS ===")
        finally:
            os.close(fd)


if __name__ == "__main__":
    main()
