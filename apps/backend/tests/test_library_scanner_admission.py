import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nexus.library_scanner_admission import admission, AdmissionUnavailable
from nexus.library_scanner_input import verified_input
from nexus.library_scanner_contract import Evidence, Verdict, validate_evidence

UNIT = "nexus-scan-" + "a"*32 + ".service"
NAME = "b"*32


class AdmissionTests(unittest.TestCase):
    def test_contention_real_process(self):
        with tempfile.TemporaryDirectory() as root:
            with admission(root):
                code = """
import sys
from nexus.library_scanner_admission import admission, AdmissionUnavailable
try:
    with admission(sys.argv[1]):
        sys.exit(3)
except AdmissionUnavailable:
    sys.exit(0)
"""
                result = subprocess.run([sys.executable, "-c", code, root], timeout=5)
                self.assertEqual(result.returncode, 0)
            with admission(root):
                pass

    def test_unreconciled_marker_persists(self):
        with tempfile.TemporaryDirectory() as root:
            with admission(root) as lease:
                lease.begin(UNIT)
            with self.assertRaises(AdmissionUnavailable):
                with admission(root):
                    self.fail("Unreconciled admission allowed")

    def test_confirmed_completion_releases_marker(self):
        with tempfile.TemporaryDirectory() as root:
            with admission(root) as lease:
                lease.begin(UNIT)
                lease.complete()
            with admission(root):
                pass

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root, "target")
            target.write_text("unchanged")
            Path(root, "nexus-scanner-qualification.lock").symlink_to(target)
            with self.assertRaises(OSError):
                with admission(root):
                    self.fail("Symlink lock admitted")
            self.assertEqual(target.read_text(), "unchanged")

    def test_fifo_refused_without_io(self):
        with tempfile.TemporaryDirectory() as root:
            os.mkfifo(Path(root, NAME), mode=0o600)
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with self.assertRaises(PermissionError):
                    with verified_input(fd, NAME, sha256=hashlib.sha256(b"").hexdigest(),
                                        size=0, max_bytes=1024, cancelled=lambda: False):
                        self.fail("FIFO opened")
            finally:
                os.close(fd)

    def test_unidentified_signatures_cannot_publish_clean(self):
        for version, signatures in [("unverified", "1"), ("1", "unverified"), ("1", "UNKNOWN")]:
            evidence = Evidence(Verdict.CLEAN, "a"*64, 1, "clamav", version, signatures, "test")
            with self.assertRaises(ValueError):
                validate_evidence(evidence, sha256="a"*64, size=1, policy_id="test")

    def test_revocation_reports_interruption(self):
        with tempfile.TemporaryDirectory() as root:
            data = b"fixture"
            path = Path(root, NAME)
            path.write_bytes(data)
            path.chmod(0o600)
            fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with self.assertRaises(InterruptedError):
                    with verified_input(fd, NAME, sha256=hashlib.sha256(data).hexdigest(),
                                        size=len(data), max_bytes=1024, cancelled=lambda: True):
                        self.fail("Cancelled input accessed")
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()
