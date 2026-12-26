import importlib
import os
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_torrent_relay_guardian import QUALIFY

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    harness = importlib.import_module("qualify_library_torrent_resume")
finally:
    sys.path.remove(str(SCRIPTS))

HASH = bytes(range(20))
HELLO = harness.HANDSHAKE + bytes(8) + HASH + b"-NXTEST-" + b"3" * 12
NATIVE = HELLO[:20] + bytes((0, 0, 0, 0, 0, 16, 0, 13)) + HELLO[28:]


class LedgerTests(unittest.TestCase):
    def test_exact_piece_coverage_and_duplicates(self):
        ledger = harness.PieceLedger({0, 1})
        ledger.add(0, 0, 8192)
        ledger.add(0, 8192, 8192)
        ledger.add(1, 0, 16384)
        self.assertEqual(ledger.verify(), 32768)
        for index, offset, length in ((0, 8191, 2), (2, 0, 1),
                                      (1, 16383, 2), (1, -1, 1)):
            with self.subTest(index=index, offset=offset, length=length):
                with self.assertRaises(ValueError):
                    ledger.add(index, offset, length)

    def test_incomplete_and_gap(self):
        for ranges in (((0, 8192),), ((0, 8192), (8193, 8191))):
            with self.subTest(ranges=ranges):
                ledger = harness.PieceLedger({0})
                for offset, length in ranges:
                    ledger.add(0, offset, length)
                with self.assertRaises(AssertionError):
                    ledger.verify()

    def test_disk_verifier_rejects_corruption_and_short_piece(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.bin"
            path.write_bytes(harness.PIECES[0] + b"\x00" * 16384 +
                             harness.PIECES[2] + harness.PIECES[3][:-1])
            self.assertEqual(harness.disk_verified(path), frozenset({0, 2}))
            path.write_bytes(harness.DATA)
            self.assertEqual(harness.disk_verified(path), frozenset(range(4)))


class ResumeTransportTests(unittest.TestCase):
    def simulated_phase(self, guardian, fd, path, *, interrupt, request_old=False):
        ready = threading.Event()
        errors, threads = [], []

        def connect(endpoint):
            def engine():
                try:
                    with socket.create_connection(endpoint, timeout=3) as s:
                        s.sendall(NATIVE)
                        self.assertEqual(harness.receive(s, 48), HELLO[:48])
                        harness.receive(s, 20)
                        self.assertEqual(harness.receive(s, 6), harness.packet(5, b"\xf0"))
                        s.sendall(harness.packet(2))
                        self.assertEqual(harness.receive(s, 5), harness.packet(1))
                        wanted = (0, 1) if interrupt else (2, 3)
                        if request_old:
                            wanted = (0, 3)
                        with path.open("r+b") as f:
                            for index in wanted:
                                s.sendall(harness.packet(6, struct.pack(">III", index, 0, 16384)))
                                response = harness.receive(s, 16397)
                                self.assertEqual(response, harness.packet(
                                    7, struct.pack(">II", index, 0) + harness.PIECES[index]))
                                f.seek(index * 16384)
                                f.write(response[13:])
                            f.flush()
                        if interrupt:
                            s.sendall(harness.packet(6, struct.pack(">III", 2, 0, 16384)))
                        else:
                            s.shutdown(socket.SHUT_WR)
                        ready.set()
                        self.assertEqual(s.recv(1), b"")
                except Exception as exc:
                    errors.append(exc)
            t = threading.Thread(target=engine, daemon=True)
            threads.append(t)
            t.start()

        try:
            result = harness.exercise_phase(guardian, fd, HASH, interrupt=interrupt,
                                            connect=connect, ready=ready.is_set,
                                            disconnect=lambda: None, timeout=3)
        finally:
            for t in threads:
                t.join(4)
                self.assertFalse(t.is_alive())
        self.assertEqual(errors, [])
        return result

    def test_real_guardian_stop_and_disk_verified_resume_simulated_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                g = RuntimeGuardian(root / "guardian.sqlite", Policy(allowed=frozenset(
                    {QUALIFY, "guardian.stop", "guardian.resume"})))
                path = root / "fixture.bin"
                path.write_bytes(bytes(len(harness.DATA)))
                self.assertEqual(self.simulated_phase(g, fd, path, interrupt=True), 32768)
                self.assertEqual(harness.disk_verified(path), harness.FIRST)
                self.assertTrue(g.status()["stopped"])
                harness.assert_stopped_denies(g, fd, HASH)
                g.set_stopped(False)
                self.assertEqual(self.simulated_phase(g, fd, path, interrupt=False), 32768)
                self.assertEqual(path.read_bytes(), harness.DATA)
            finally:
                os.close(fd)

    def test_redownload_of_verified_piece_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                g = RuntimeGuardian(root / "guardian.sqlite", Policy(allowed=frozenset({QUALIFY})))
                path = root / "fixture.bin"
                path.write_bytes(harness.PIECES[0] + harness.PIECES[1] + bytes(32768))
                with self.assertRaises(RuntimeError):
                    self.simulated_phase(g, fd, path, interrupt=False, request_old=True)
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()
