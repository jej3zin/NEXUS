import socket
import struct
import threading
import unittest

from nexus.library_torrent_wire_relay import relay
from nexus.library_torrent_wire_policy import WireRejected

HASH = bytes(20)
HELLO = b"\x13BitTorrent protocol" + bytes(48)

class RelayTests(unittest.TestCase):
    def setup_relay(self, **options):
        a, engine = socket.socketpair()
        b, peer = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        a.settimeout(3)
        b.settimeout(3)
        errors = []
        def run():
            try:
                relay(engine, peer, info_hash=HASH,
                      cancelled=options.pop("cancelled", lambda: False),
                      **options)
            except Exception as exc:
                errors.append(exc)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.addCleanup(t.join, 4)
        return a, b, t, errors

    def test_bidirectional_and_piece_rejection(self):
        a, b, t, errors = self.setup_relay(timeout_seconds=5)
        a.sendall(HELLO)
        self.assertEqual(b.recv(68, socket.MSG_WAITALL), HELLO)
        b.sendall(b"fixture")
        self.assertEqual(a.recv(7, socket.MSG_WAITALL), b"fixture")
        a.sendall(struct.pack(">I", 10) + b"\x07" + bytes(9))
        self.assertEqual(b.recv(1), b"")
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertIsInstance(errors[0], WireRejected)

    def test_cancel(self):
        event = threading.Event()
        a, b, t, errors = self.setup_relay(cancelled=event.is_set)
        event.set()
        self.assertEqual(b.recv(1), b"")
        t.join(3)
        self.assertIsInstance(errors[0], InterruptedError)

    def test_budget(self):
        a, b, t, errors = self.setup_relay(max_bytes=67)
        a.sendall(HELLO)
        self.assertEqual(b.recv(1), b"")
        t.join(3)
        self.assertIsInstance(errors[0], ValueError)

    def test_deadline(self):
        a, b, t, errors = self.setup_relay(timeout_seconds=.1)
        self.assertEqual(b.recv(1), b"")
        t.join(3)
        self.assertIsInstance(errors[0], TimeoutError)

    def test_reject_inet(self):
        a = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        b, c = socket.socketpair()
        self.addCleanup(c.close)
        with self.assertRaises(ValueError):
            relay(a, b, info_hash=HASH, cancelled=lambda: False)
        self.assertEqual(a.fileno(), -1)
        self.assertEqual(b.fileno(), -1)

    def test_reject_duplicate_socket(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        duplicate = b.dup()
        self.addCleanup(duplicate.close)
        self.assertNotEqual(b.fileno(), duplicate.fileno())
        with self.assertRaisesRegex(ValueError, "distinct endpoints"):
            relay(b, duplicate, info_hash=HASH, cancelled=lambda: False)
        self.assertEqual(b.fileno(), -1)
        self.assertEqual(duplicate.fileno(), -1)

    def test_reject_same_socket(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        with self.assertRaisesRegex(ValueError, "distinct endpoints"):
            relay(b, b, info_hash=HASH, cancelled=lambda: False)
        self.assertEqual(b.fileno(), -1)

    def test_congested_inbound_does_not_block_outbound(self):
        a, b, t, errors = self.setup_relay(timeout_seconds=5)
        a.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        a.sendall(HELLO)
        self.assertEqual(b.recv(68, socket.MSG_WAITALL), HELLO)
        payload = bytes(512 * 1024)
        def flood():
            try:
                b.sendall(payload)
            except OSError:
                pass
        sender = threading.Thread(target=flood, daemon=True)
        sender.start()
        self.addCleanup(sender.join, 4)
        a.sendall(bytes(4))
        self.assertEqual(b.recv(4, socket.MSG_WAITALL), bytes(4))
        received = bytearray()
        while len(received) < len(payload):
            chunk = a.recv(min(8192, len(payload) - len(received)))
            self.assertTrue(chunk)
            received.extend(chunk)
        self.assertEqual(received, payload)
        sender.join(3)
        self.assertFalse(sender.is_alive())
        a.shutdown(socket.SHUT_WR)
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(errors, [])

    def test_truncated_engine_stream(self):
        a, b, t, errors = self.setup_relay()
        a.sendall(HELLO[:20])
        a.shutdown(socket.SHUT_WR)
        self.assertEqual(b.recv(1), b"")
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertIsInstance(errors[0], WireRejected)

    def test_peer_disconnect_is_failure(self):
        a, b, t, errors = self.setup_relay()
        b.shutdown(socket.SHUT_WR)
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ConnectionError)

    def test_invalid_limits(self):
        for options in (
            {"timeout_seconds": float("nan")},
            {"timeout_seconds": float("inf")},
            {"timeout_seconds": True},
            {"timeout_seconds": 0},
            {"max_bytes": True},
            {"max_bytes": 1.5},
            {"max_bytes": 1048577},
        ):
            with self.subTest(options=options):
                a, engine = socket.socketpair()
                b, peer = socket.socketpair()
                try:
                    with self.assertRaisesRegex(ValueError, "limits"):
                        relay(engine, peer, info_hash=HASH,
                              cancelled=lambda: False, **options)
                    self.assertEqual(engine.fileno(), -1)
                    self.assertEqual(peer.fileno(), -1)
                finally:
                    for s in (a, b, engine, peer):
                        s.close()
