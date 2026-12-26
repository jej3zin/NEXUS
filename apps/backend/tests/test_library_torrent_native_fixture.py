import hashlib
import os
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_quarantine_worker import worker_lease
from nexus.library_torrent_relay_guardian import QUALIFY, guarded_native_fixture_relay
from nexus.library_torrent_wire_policy import DownloadOnlyWire, NativeFixtureWire, WireRejected

HASH = bytes(range(20))
HELLO = b"\x13BitTorrent protocol" + bytes(8) + HASH + bytes(20)
NATIVE = HELLO[:20] + bytes((0, 0, 0, 0, 0, 16, 0, 13)) + HELLO[28:]
LENGTHS = (16384, 37)


def frame(kind, body=b""):
    return struct.pack(">I", len(body) + 1) + bytes((kind,)) + body


def block(index, offset, length):
    return struct.pack(">III", index, offset, length)


def exact(sock, size):
    result = bytearray()
    while len(result) < size:
        part = sock.recv(size - len(result))
        if not part:
            raise EOFError("fixture ended")
        result.extend(part)
    return bytes(result)


class NativeWireTests(unittest.TestCase):
    def test_normalization_at_every_fragment(self):
        req = frame(6, block(1, 0, 37))
        stream = NATIVE + frame(5, b"\xc0") + frame(4, bytes(4)) + frame(1) + req
        for split in range(len(stream) + 1):
            with self.subTest(split=split):
                wire = NativeFixtureWire(HASH, LENGTHS)
                self.assertEqual(wire.feed(stream[:split]) + wire.feed(stream[split:]),
                                 HELLO + req)
                wire.finish()

    def test_strict_profile_unchanged(self):
        with self.assertRaises(WireRejected):
            DownloadOnlyWire(HASH).feed(NATIVE)
        for packet in (frame(4, bytes(4)), frame(5, b"\xc0"), frame(1)):
            with self.assertRaises(WireRejected):
                DownloadOnlyWire(HASH).feed(HELLO + packet)

    def test_unknown_capabilities_and_bad_frames(self):
        bad_hello = bytearray(NATIVE)
        bad_hello[27] |= 16  # hybrid/v2 upgrade is not part of this fixture.
        with self.assertRaises(WireRejected):
            NativeFixtureWire(HASH, LENGTHS).feed(bytes(bad_hello))
        for packet in (frame(4, struct.pack(">I", 2)), frame(4, b""),
                       frame(5, b"\xc1"), frame(5, b""), frame(5, b"\x00\x00"),
                       frame(1, b"x"), frame(6, block(2, 0, 1)),
                       frame(8, block(1, 36, 2)), frame(6, block(0, 0, 0)),
                       frame(20, b"extension"), frame(9, b"\x00\x01")):
            with self.subTest(packet=packet), self.assertRaises(WireRejected):
                NativeFixtureWire(HASH, LENGTHS).feed(NATIVE + packet)

    def test_piece_rejected_at_every_fragment(self):
        packet = frame(7, bytes(8) + b"private payload")
        for split in range(len(packet)):
            with self.subTest(split=split):
                wire = NativeFixtureWire(HASH, LENGTHS)
                self.assertEqual(wire.feed(NATIVE + packet[:split]), HELLO)
                with self.assertRaises(WireRejected):
                    wire.feed(packet[split:])
                with self.assertRaises(WireRejected):
                    wire.feed(frame(2))

    def test_piece_layout_limits(self):
        for lengths in ((), (0,), (True,), (16385,), (1,) * 65, [1]):
            with self.subTest(lengths=lengths), self.assertRaises(ValueError):
                NativeFixtureWire(HASH, lengths)


class RealGuardianRelayTests(unittest.TestCase):
    def setup_relay(self, *, allowed=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        policy = {QUALIFY, "guardian.stop"} if allowed else set()
        g = RuntimeGuardian(root / "guardian.sqlite", Policy(allowed=frozenset(policy)))
        a, engine = socket.socketpair()
        b, peer = socket.socketpair()
        for sock in (a, b, engine, peer):
            self.addCleanup(sock.close)
            sock.settimeout(3)
        errors = []
        def run():
            try:
                guarded_native_fixture_relay(
                    g, fd, engine, peer, info_hash=HASH, piece_lengths=LENGTHS,
                    cancelled=lambda: False, timeout_seconds=3)
            except Exception as exc:
                errors.append(exc)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.addCleanup(t.join, 4)
        return a, b, g, fd, t, errors

    def test_transfer_and_audit(self):
        a, b, g, fd, t, errors = self.setup_relay()
        a.sendall(NATIVE + frame(2))
        self.assertEqual(exact(b, len(HELLO) + 5), HELLO + frame(2))
        source = (b"Q" * 16384, b"R" * 37)
        received = bytearray()
        for index, data in enumerate(source):
            request = frame(6, block(index, 0, len(data)))
            a.sendall(request)
            self.assertEqual(exact(b, len(request)), request)
            response = frame(7, struct.pack(">II", index, 0) + data)
            b.sendall(response)
            self.assertEqual(exact(a, len(response) - len(data)), response[:-len(data)])
            received.extend(exact(a, len(data)))
            a.sendall(frame(4, struct.pack(">I", index)))
        self.assertEqual(hashlib.sha256(received).digest(),
                         hashlib.sha256(b"".join(source)).digest())
        a.shutdown(socket.SHUT_WR)
        self.assertEqual(b.recv(1), b"")  # HAVE messages were suppressed.
        t.join(4)
        self.assertFalse(t.is_alive())
        self.assertEqual(errors, [])
        self.assertTrue(g.audit(action=QUALIFY, decision="allow"))
        with worker_lease(fd):
            pass

    def test_partial_and_complete_upload_attempt(self):
        for have in (b"\x80", b"\xc0"):
            with self.subTest(have=have):
                a, b, g, fd, t, errors = self.setup_relay()
                a.sendall(NATIVE + frame(5, have) + frame(1))
                self.assertEqual(exact(b, len(HELLO)), HELLO)
                challenge = frame(6, block(0, 0, 32))
                b.sendall(challenge)
                self.assertEqual(exact(a, len(challenge)), challenge)
                a.sendall(frame(7, bytes(8) + b"S" * 32))
                self.assertEqual(b.recv(1), b"")
                t.join(4)
                self.assertFalse(t.is_alive())
                self.assertEqual(len(errors), 1)
                self.assertIsInstance(errors[0], WireRejected)
                with worker_lease(fd):
                    pass

    def test_live_revocation(self):
        a, b, g, fd, t, errors = self.setup_relay()
        a.sendall(NATIVE)
        self.assertEqual(exact(b, len(HELLO)), HELLO)
        g.set_stopped(True)
        self.assertEqual(b.recv(1), b"")
        t.join(4)
        self.assertFalse(t.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], InterruptedError)
        with worker_lease(fd):
            pass

    def test_real_denial(self):
        a, b, g, fd, t, errors = self.setup_relay(allowed=False)
        self.assertEqual(b.recv(1), b"")
        t.join(4)
        self.assertFalse(t.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], PermissionError)
        self.assertTrue(g.audit(action=QUALIFY, decision="deny"))


class NativeHarnessTests(unittest.TestCase):
    def test_real_loopback_bridge_to_guarded_synthetic_peer(self):
        # The engine is simulated, but TCP/Unix bridge, Guardian and relay are real.
        import importlib.util
        import time
        source = Path(__file__).resolve().parents[3] / "scripts/qualify_library_torrent_relay.py"
        spec = importlib.util.spec_from_file_location("native_fixture", source)
        harness = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(harness)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guardian = RuntimeGuardian(root / "guardian.sqlite",
                                       Policy(allowed=frozenset({QUALIFY})))
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            self.addCleanup(os.close, fd)
            a, engine = socket.socketpair()
            b, peer = socket.socketpair()
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            for sock in (a, engine, b, peer, listener):
                self.addCleanup(sock.close)
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            endpoint = listener.getsockname()
            deadline = time.monotonic() + 5
            requested, errors, threads = set(), [], []

            def start(function, *args, **kwargs):
                def run():
                    try:
                        function(*args, **kwargs)
                    except Exception as exc:
                        errors.append(exc)
                t = threading.Thread(target=run, daemon=True)
                threads.append(t)
                t.start()

            start(harness.serve_fixture, b, HASH, requested)
            start(guarded_native_fixture_relay, guardian, fd, engine, peer,
                  info_hash=HASH, piece_lengths=tuple(map(len, harness.PIECES)),
                  cancelled=lambda: False, timeout_seconds=5)
            start(harness.bridge, listener, a, deadline)
            with socket.create_connection(endpoint, timeout=3) as simulated:
                simulated.sendall(NATIVE)
                self.assertEqual(exact(simulated, 48), HELLO[:48])
                exact(simulated, 20)
                self.assertEqual(exact(simulated, 6), frame(5, b"\xf0"))
                simulated.sendall(frame(2))
                self.assertEqual(exact(simulated, 5), frame(1))
                received = bytearray()
                for index, piece in enumerate(harness.PIECES):
                    simulated.sendall(frame(6, block(index, 0, len(piece))))
                    self.assertEqual(exact(simulated, 13),
                                     struct.pack(">I", len(piece) + 9) + b"\x07" +
                                     struct.pack(">II", index, 0))
                    received.extend(exact(simulated, len(piece)))
                    simulated.sendall(frame(4, struct.pack(">I", index)))
                simulated.shutdown(socket.SHUT_WR)
                self.assertEqual(simulated.recv(1), b"")
            for t in threads:
                t.join(6)
                self.assertFalse(t.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(received, harness.DATA)
            self.assertEqual(requested, set(range(len(harness.PIECES))))
