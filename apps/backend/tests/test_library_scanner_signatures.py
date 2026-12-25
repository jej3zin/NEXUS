import hashlib
import json
import subprocess
import sys
import os
import tempfile
import unittest
from contextlib import nullcontext
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from nexus import library_scanner_executor as executor
from nexus.library_scanner_contract import Verdict
from nexus.library_scanner_limits import ScannerLimits
from nexus.library_scanner_runner import build_pinned_command
from nexus.library_scanner_signatures import NAMES, snapshot_signatures, verify_metadata
from nexus.library_scanner_snapshot import sealed_snapshot
from nexus.library_scanner_transport import transport_payload, RECEIVER, describe

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc)
VERSIONS = ("63", "28221", "339")
UNIT = "nexus-scan-" + "a" * 32 + ".service"
SUMMARY = b"stdin: OK\n----------- SCAN SUMMARY -----------\nKnown viruses: 3628216\nEngine version: 1.5.5\nScanned files: 2\nInfected files: 0\n"


def report(daily="24 Dec 2026 06:26 +0000"):
    return "".join(
        f"File: /signatures/{name}.cvd\nBuild time: "
        f"{daily if name == 'daily' else '16 Dec 2025 23:18 +0000'}\n"
        f"Version: {version}\nVerification OK.\n"
        for name, version in zip(NAMES, VERSIONS)).encode()


class SignatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name, version in zip(NAMES, VERSIONS):
            (self.root / (name + ".cvd")).write_bytes(name.encode())
            (self.root / (name + "-" + version + ".cvd.sign")).write_bytes(version.encode())

    def capture(self, stop=lambda: False):
        return snapshot_signatures(stop, directory=self.root)

    def test_sealed_exact_files_survive_source_change(self):
        with self.capture() as snapshot:
            self.assertEqual(snapshot.versions, VERSIONS)
            original = snapshot.digest
            path = dict(snapshot.bindings)["daily.cvd"]
            (self.root / "daily.cvd").write_bytes(b"changed")
            self.assertEqual(os.pread(path, 5, 0), b"daily")
            with self.assertRaises(OSError):
                os.pwrite(path, b"other", 0)
        with self.capture() as snapshot:
            self.assertNotEqual(snapshot.digest, original)

    def test_reject_symlink_fifo_and_ambiguous_set(self):
        p = self.root / "daily.cvd"
        p.unlink()
        p.symlink_to(self.root / "main.cvd")
        with self.assertRaises(ValueError), self.capture():
            pass
        p.unlink()
        os.mkfifo(p)
        with self.assertRaises(ValueError), self.capture():
            pass
        p.unlink()
        p.write_bytes(b"daily")
        (self.root / "daily-123.cvd.sign").write_bytes(b"extra")
        with self.assertRaises(ValueError), self.capture():
            pass

    def test_cancel_and_budget(self):
        with self.assertRaises(InterruptedError), self.capture(lambda: True):
            pass
        with patch("nexus.library_scanner_signatures.MAX_TOTAL", 2):
            with self.assertRaises(ValueError), self.capture():
                pass

    def test_metadata_requires_all_verified_current_exact_versions(self):
        with self.capture() as snapshot:
            metadata = verify_metadata(0, report(), snapshot, now=NOW)
            self.assertIn("daily28221", metadata)
            self.assertTrue(metadata.endswith(snapshot.digest))
            for code, output in [
                (1, report()), (0, report().replace(b"Verification OK.", b"failed", 1)),
                (0, report().replace(b"Version: 63", b"Version: 64")),
                (0, report("01 Dec 2026 06:26 +0000")),
                (0, report("26 Dec 2026 06:26 +0000")),
                (0, report().replace(b"/signatures/daily.cvd", b"/wrong/daily.cvd")),
            ]:
                with self.subTest(code=code, output=output), self.assertRaises(ValueError):
                    verify_metadata(code, output, snapshot, now=NOW)

    def test_same_bindings_for_verify_and_scan(self):
        with self.capture() as snapshot:
            verify = build_pinned_command(ScannerLimits(), UNIT, snapshot, verify=True)
            scan = build_pinned_command(ScannerLimits(), UNIT, snapshot)
            self.assertNotIn("/var/lib/clamav", verify)
            self.assertNotIn("/var/lib/clamav", scan)
            for command in (verify, scan):
                self.assertNotIn("/proc/", " ".join(command))
                self.assertIn("/usr/bin/python3", command)
                self.assertIn("--unshare-all", command)
                self.assertIn("--ro-bind-data", RECEIVER)
                metadata = json.loads(command[command.index(RECEIVER) + 1])
                self.assertEqual(metadata[0], [list(r) for r in describe(snapshot)])
                self.assertEqual(metadata[1], snapshot.digest)
            self.assertIn("/usr/bin/bash", verify)
            self.assertIn("/usr/bin/clamscan", scan)

    def test_receiver_transfers_real_sealed_fds_and_candidate(self):
        # Substitute only the final Bubblewrap executable; the real fixed
        # receiver runs in a fresh interpreter with no inherited snapshot fds.
        script = self.root / "inspect"
        script.write_text("""#!/usr/bin/python3
import fcntl, os, sys
args = sys.argv[1:]
assert len(args) == 22, args
assert args[-4:] == ['--remount-ro', '/signatures', '--', '/usr/bin/true']
expected = [b'main', b'63', b'daily', b'28221', b'bytecode', b'339']
for i, content in enumerate(expected):
    flag, number, name = args[3*i:3*i+3]
    assert flag == '--ro-bind-data' and name.startswith('/signatures/')
    fd = int(number)
    assert os.read(fd, 999) == content
    assert fcntl.fcntl(fd, 1034) & 15 == 15
assert fcntl.fcntl(0, 1034) & 15 == 15
assert os.read(0, 999) == b'fixture'
assert not os.read(0, 1)
print('RECEIVER PASS')
""")
        script.chmod(0o700)
        data = b"fixture"
        digest = hashlib.sha256(data).hexdigest()
        with self.capture() as snapshot, tempfile.TemporaryFile() as source:
            source.write(data)
            source.flush()
            metadata = json.dumps((describe(snapshot), snapshot.digest, len(data), digest))
            cmd = [sys.executable, "-I", "-S", "-c", RECEIVER, metadata,
                   str(script), "--", "/usr/bin/true"]
            with transport_payload(snapshot, lambda: False, source_fd=source.fileno(),
                                   size=len(data)) as payload:
                raw = os.pread(payload, os.fstat(payload).st_size, 0)
                good = subprocess.run(cmd, stdin=payload, capture_output=True, timeout=5)
                self.assertEqual(good.returncode, 0, good.stderr.decode())
                self.assertIn(b"RECEIVER PASS", good.stdout)
            for invalid in (b"X"+raw[1:], raw[:-1], raw+b"x", raw[:-1]+b"x"):
                with self.subTest(invalid=invalid):
                    failed = subprocess.run(cmd, input=invalid, capture_output=True, timeout=5)
                    self.assertNotEqual(failed.returncode, 0)
                    self.assertNotIn(b"RECEIVER PASS", failed.stdout)

    def test_transport_cancel_keeps_service_unstarted(self):
        with self.capture() as snapshot:
            with self.assertRaises(InterruptedError), transport_payload(snapshot, lambda: True):
                pass

    def test_candidate_verification_gates_scan(self):
        data = b"fixture"
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryFile() as source:
            source.write(data)
            source.flush()
            with sealed_snapshot(source.fileno(), sha256=digest, size=len(data),
                                 max_bytes=1024, cancelled=lambda: False) as fd:
                for passed in (True, False):
                    lease = Mock()
                    with self.capture() as snapshot, patch.object(executor.os, "getuid", return_value=1000), patch.object(executor, "admission", return_value=nullcontext(lease)), patch.object(executor, "snapshot_signatures", return_value=nullcontext(snapshot)), patch.object(executor, "verify_metadata", side_effect=lambda c, o, s: verify_metadata(c, o, s, now=NOW)), patch.object(executor, "_run", side_effect=[(0 if passed else 1, report()), (0, SUMMARY)]) as run:
                        result = executor.execute_signature_candidate(fd, sha256=digest,
                            size=len(data), policy_id="test", cancelled=lambda: False)
                        self.assertEqual(result.verdict, Verdict.SUSPICIOUS if passed else Verdict.ERROR)
                        self.assertEqual(run.call_count, 2 if passed else 1)
                        self.assertEqual(lease.complete.call_count, run.call_count)
                        if passed:
                            self.assertTrue(result.signatures_version.endswith(snapshot.digest))
                        else:
                            self.assertEqual(result.signatures_version, "unverified")


if __name__ == "__main__":
    unittest.main()
