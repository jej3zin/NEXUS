import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
from contextlib import nullcontext

from nexus import library_scanner_executor as s
from nexus.library_scanner_contract import Verdict
from nexus.library_scanner_snapshot import sealed_snapshot

SUMMARY = b"----------- SCAN SUMMARY -----------\nKnown viruses: 3628216\nEngine version: 1.5.5\nScanned files: 2\n"
CLEAN = b"stdin: OK\n" + SUMMARY + b"Infected files: 0\n"
FOUND = b"stdin: Eicar-Test-Signature FOUND\n" + SUMMARY + b"Infected files: 1\n"
UNIT = "nexus-scan-" + "a" * 32 + ".service"


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.lease = Mock()
        for name, value in [("admission", nullcontext(self.lease)), ("_unit_inactive", True)]:
            patcher = patch.object(s, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_clean_is_inconclusive_until_coverage_qualified(self):
        self.assertEqual(s._interpret(0, CLEAN), (Verdict.SUSPICIOUS, "1.5.5"))

    def test_detection(self):
        self.assertEqual(s._interpret(1, FOUND)[0], Verdict.DETECTED)

    def test_limit_detection_is_inconclusive(self):
        output = FOUND.replace(b"Eicar-Test-Signature", b"Heuristics.Limits.Exceeded")
        self.assertEqual(s._interpret(1, output)[0], Verdict.SUSPICIOUS)

    def test_launcher_failure_and_incomplete_output(self):
        for code, output in [(1, b"bwrap: failure"), (0, b"stdin: OK"), (2, CLEAN), (0, FOUND)]:
            self.assertEqual(s._interpret(code, output)[0], Verdict.ERROR)

    def test_default_remains_disabled(self):
        with patch.object(s, "_run") as run:
            result = s.execute(-1, sha256="0"*64, size=0, policy_id="test", cancelled=lambda: False)
            self.assertEqual(result.verdict, Verdict.UNAVAILABLE)
            run.assert_not_called()

    def test_sealed_snapshot_delivered_without_original_path(self):
        data = b"fixture"
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryFile() as source:
            source.write(data)
            source.flush()
            with sealed_snapshot(source.fileno(), sha256=digest, size=len(data),
                                 max_bytes=1024, cancelled=lambda: False) as fd:
                def run(unit, stream, cancelled, **kwargs):
                    self.assertRegex(unit, r"^nexus-scan-[0-9a-f]{32}\.service$")
                    self.assertEqual(os.read(stream, len(data)), data)
                    with self.assertRaises(OSError):
                        os.write(stream, b"x")
                    return 1, FOUND
                with patch.object(s.os, "getuid", return_value=1000), patch.object(s, "_run", side_effect=run):
                    result = s.execute_candidate(fd, sha256=digest, size=len(data),
                                                 policy_id="test", cancelled=lambda: False)
                    self.assertEqual(result.verdict, Verdict.DETECTED)
                    self.assertEqual(result.signatures_version, "unverified")

    def test_unsealed_input_rejected_before_launch(self):
        with tempfile.TemporaryFile() as source, patch.object(s.os, "getuid", return_value=1000), patch.object(s, "_run") as run:
            result = s.execute_candidate(source.fileno(), sha256="0"*64, size=0,
                                         policy_id="test", cancelled=lambda: False)
            self.assertEqual(result.verdict, Verdict.ERROR)
            run.assert_not_called()

    def test_cancel_before_launch(self):
        with patch.object(s, "_run") as run:
            result = s.execute_candidate(-1, sha256="0"*64, size=0, policy_id="test", cancelled=lambda: True)
            self.assertEqual(result.verdict, Verdict.INTERRUPTED)
            run.assert_not_called()

    def test_digest_mismatch_rejected(self):
        data = b"fixture"
        with tempfile.TemporaryFile() as source:
            source.write(data)
            source.flush()
            with sealed_snapshot(source.fileno(), sha256=hashlib.sha256(data).hexdigest(),
                                 size=len(data), max_bytes=1024, cancelled=lambda: False) as fd:
                with patch.object(s.os, "getuid", return_value=1000), patch.object(s, "_run") as run:
                    result = s.execute_candidate(fd, sha256="0"*64, size=len(data),
                                                 policy_id="test", cancelled=lambda: False)
                    self.assertEqual(result.verdict, Verdict.ERROR)
                    run.assert_not_called()

    def test_unconfirmed_cleanup_retains_marker(self):
        data = b"fixture"
        digest = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryFile() as source:
            source.write(data)
            source.flush()
            with sealed_snapshot(source.fileno(), sha256=digest, size=len(data),
                                 max_bytes=1024, cancelled=lambda: False) as fd:
                with patch.object(s.os, "getuid", return_value=1000), patch.object(s, "_run", side_effect=s.CleanupUnconfirmed("pending")):
                    result = s.execute_candidate(fd, sha256=digest, size=len(data),
                                                 policy_id="test", cancelled=lambda: False)
                    self.assertEqual(result.verdict, Verdict.ERROR)
                    self.lease.begin.assert_called_once()
                    self.lease.complete.assert_not_called()

    def test_unconfirmed_normal_completion_is_not_success(self):
        with tempfile.TemporaryFile() as source, patch.object(s, "build_isolated_command", return_value=[sys.executable, "-c", "print('ok')"]), patch.object(s, "_stop_unit", return_value=True), patch.object(s, "_unit_inactive", return_value=False):
            with self.assertRaises(s.CleanupUnconfirmed):
                s._run(UNIT, source.fileno(), lambda: False, timeout_seconds=3)

    def test_cleanup_failure_is_not_reported_as_success(self):
        with tempfile.TemporaryFile() as source, patch.object(s, "build_isolated_command", return_value=[sys.executable, "-c", "import time; time.sleep(10)"]), patch.object(s, "_stop_unit", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "cleanup not confirmed"):
                s._run(UNIT, source.fileno(), lambda: True, timeout_seconds=3)

    def test_real_pipe_and_wait_with_benign_substitute(self):
        with tempfile.TemporaryFile() as source, patch.object(s, "build_isolated_command", return_value=[sys.executable, "-c", "print('ok')"]):
            self.assertEqual(s._run(UNIT, source.fileno(), lambda: False, timeout_seconds=3), (0, b"ok\n"))

    def test_timeout_cancel_and_budget_stop_unit(self):
        for code, cancel, timeout, error in [
            ("import time; time.sleep(10)", lambda: False, .1, TimeoutError),
            ("import time; time.sleep(10)", lambda: True, 3, InterruptedError),
            ("import sys; sys.stdout.write('x'*100000); sys.stdout.flush()", lambda: False, 3, RuntimeError),
        ]:
            with self.subTest(error=error), tempfile.TemporaryFile() as source, patch.object(s, "build_isolated_command", return_value=[sys.executable, "-c", code]), patch.object(s, "_stop_unit", return_value=True) as stop:
                with self.assertRaises(error):
                    s._run(UNIT, source.fileno(), cancel, timeout_seconds=timeout)
                stop.assert_called_once_with(UNIT)


if __name__ == "__main__":
    unittest.main()
