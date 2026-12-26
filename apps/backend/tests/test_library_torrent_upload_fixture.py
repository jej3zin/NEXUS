import importlib
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from nexus.library_torrent_wire_policy import NativeFixtureWire, WireRejected, WireUploadRejected

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    harness = importlib.import_module("qualify_library_torrent_upload")
finally:
    sys.path.remove(str(SCRIPTS))

HASH = bytes(range(20))
HELLO = harness.HANDSHAKE + bytes(8) + HASH + b"-NXTEST-" + b"0" * 12
NATIVE = HELLO[:20] + bytes((0, 0, 0, 0, 0, 16, 0, 13)) + HELLO[28:]


class RejectionTests(unittest.TestCase):
    def test_valid_payload_typed_rejection_all_split_boundaries(self):
        payload = harness.packet(7, bytes(8) + b"data")
        for split in range(len(payload)):
            wire = NativeFixtureWire(HASH, (16,))
            self.assertEqual(wire.feed(NATIVE + payload[:split]), HELLO)
            with self.assertRaises(WireUploadRejected):
                wire.feed(payload[split:])
            with self.assertRaises(WireRejected):
                wire.feed(harness.packet(2))

    def test_malformed_piece_cannot_qualify_native_upload(self):
        for body in (bytes(8), struct.pack(">II", 1, 0) + b"x",
                     struct.pack(">II", 0, 16) + b"x"):
            wire = NativeFixtureWire(HASH, (16,))
            wire.feed(NATIVE)
            try:
                wire.feed(harness.packet(7, body))
            except WireUploadRejected:
                self.fail("Malformed PIECE counted as qualified upload")
            except WireRejected:
                pass
            else:
                self.fail("Malformed PIECE allowed")

    def test_passive_trace_fragmentation_and_mismatch(self):
        stream = NATIVE + harness.packet(1) + harness.packet(7, harness.PAYLOAD)
        for split in (0, 1, 67, 68, 73, 74, 8192, len(stream)-1, len(stream)):
            trace = harness.EngineTrace(HASH)
            trace.feed(stream[:split])
            trace.feed(stream[split:])
            self.assertTrue(trace.unchoked.is_set())
            self.assertEqual(trace.pieces, 1)
            self.assertFalse(trace.buffer)
        trace = harness.EngineTrace(HASH)
        with self.assertRaises(ValueError):
            trace.feed(NATIVE + harness.packet(7, bytes(8) + b"wrong"))


class TransportTests(unittest.TestCase):
    def simulate(self, root, *, mediated, full, send=True):
        errors, threads = [], []

        def connect(endpoint):
            def engine():
                try:
                    with socket.create_connection(endpoint, timeout=3) as s:
                        s.sendall(NATIVE)
                        self.assertEqual(harness.receive(s, 68)[:48], HELLO[:48])
                        self.assertEqual(harness.receive(s, 6), harness.packet(5, b"\x00"))
                        self.assertEqual(harness.receive(s, 5), harness.packet(2))
                        have = b"\xf0" if full else b"\x80"
                        s.sendall(harness.packet(5, have) + harness.packet(1))
                        self.assertEqual(harness.receive(s, 17), harness.packet(6, harness.REQUEST))
                        if send:
                            frame = harness.packet(7, harness.PAYLOAD)
                            s.sendall(frame[:11])
                            s.sendall(frame[11:])
                        else:
                            s.shutdown(socket.SHUT_WR)
                        self.assertEqual(s.recv(1), b"")
                except Exception as exc:
                    errors.append(exc)
            t = threading.Thread(target=engine, daemon=True)
            threads.append(t)
            t.start()

        try:
            delivered = harness.exercise_transport(
                root, HASH, mediated=mediated, connect=connect,
                disconnect=lambda: None, timeout=3)
        finally:
            for t in threads:
                t.join(4)
                self.assertFalse(t.is_alive())
        self.assertEqual(errors, [])
        return delivered

    def test_paired_control_and_mediated_real_sockets_simulated_engine(self):
        for full in (False, True):
            for mediated in (False, True):
                with self.subTest(full=full, mediated=mediated):
                    with tempfile.TemporaryDirectory() as tmp:
                        delivered = self.simulate(Path(tmp), mediated=mediated, full=full)
                    self.assertEqual(delivered, 0 if mediated else harness.PIECE_SIZE)

    def test_no_attempt_is_not_a_successful_negative_control(self):
        for mediated in (False, True):
            with self.subTest(mediated=mediated), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises((AssertionError, RuntimeError)):
                    self.simulate(Path(tmp), mediated=mediated, full=False, send=False)


if __name__ == "__main__":
    unittest.main()
