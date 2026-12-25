import unittest

from nexus.library_scanner_coverage import assess_scan, CoverageReason as Reason
from nexus.library_scanner_contract import Verdict
from nexus.library_scanner_limits import ScannerLimits
from nexus.library_scanner_runner import build_isolated_command


def report(status="OK", *, scanned=2, infected=0, known=3628216, warning=""):
    return (
        "Running as unit: nexus-scan-fixture.service\n"
        + warning
        + f"stdin: {status}\n\n"
        "----------- SCAN SUMMARY -----------\n"
        f"Known viruses: {known}\n"
        "Engine version: 1.5.5\n"
        "Scanned directories: 0\n"
        f"Scanned files: {scanned}\nInfected files: {infected}\n"
        "Data scanned: 68 B\nData read: 34 B (ratio 2.00:1)\n"
        "Time: 34.108 sec (0 m 34 s)\n"
        "Finished with result: success\n"
    ).encode()


class CoverageTests(unittest.TestCase):
    def check(self, code, output, verdict, reason):
        assessment = assess_scan(code, output)
        self.assertEqual((assessment.verdict, assessment.reason), (verdict, reason))
        self.assertNotEqual(assessment.verdict, Verdict.CLEAN)

    def test_ok_never_proves_coverage(self):
        self.check(0, report(), Verdict.SUSPICIOUS, Reason.NO_DETECTION_COVERAGE_UNPROVEN)

    def test_signature(self):
        self.check(1, report("Eicar-Test-Signature FOUND", infected=1), Verdict.DETECTED, Reason.SIGNATURE_DETECTED)

    def test_encrypted_broken_limit_heuristic_pua(self):
        for signature, reason in [
            ("Heuristics.Encrypted.Zip", Reason.ENCRYPTED_CONTENT),
            ("Heuristics.Encrypted.PDF", Reason.ENCRYPTED_CONTENT),
            ("Heuristics.Limits.Exceeded.MaxScanSize", Reason.LIMIT_EXCEEDED),
            ("Heuristics.Broken.Executable", Reason.BROKEN_CONTENT),
            ("Heuristics.Other", Reason.HEURISTIC_ALERT),
            ("PUA.Test", Reason.POTENTIALLY_UNWANTED),
        ]:
            with self.subTest(signature=signature):
                self.check(1, report(signature+" FOUND", infected=1), Verdict.SUSPICIOUS, reason)

    def test_warning_unknown_coverage(self):
        self.check(0, report(warning="LibClamAV Warning: partial extraction\n"),
                   Verdict.SUSPICIOUS, Reason.INCOMPLETE_ANALYSIS_REPORTED)
        self.check(0, report(warning="WARNING: unsupported compression format\n"),
                   Verdict.SUSPICIOUS, Reason.UNSUPPORTED_FORMAT_REPORTED)
        self.check(2, report("unsupported format ERROR"), Verdict.ERROR,
                   Reason.UNSUPPORTED_FORMAT_REPORTED)

    def test_engine_error_and_zero_scans(self):
        self.check(0, report(warning="LibClamAV Error: failed to analyze\n"),
                   Verdict.ERROR, Reason.SCANNER_ERROR)
        self.check(2, report(), Verdict.ERROR, Reason.SCANNER_ERROR)
        self.check(0, report(scanned=0), Verdict.ERROR, Reason.NO_FILES_SCANNED)

    def test_duplicate_missing_contradictory_or_invalid(self):
        good = report()
        for code, output in [
            (0, good.replace(b"Infected files: 0\n", b"")),
            (0, good.replace(b"Infected files: 0\n", b"Infected files: 0\nInfected files: 1\n")),
            (0, good.replace(b"Engine version: 1.5.5\n", b"Engine version: 1.5.5\nEngine version: invalid\n")),
            (0, good.replace(b"stdin: OK", b"stdin: OK\nstdin: Eicar-Test-Signature FOUND")),
            (0, good.replace(b"stdin: OK", b"stdin: Eicar-Test-Signature FOUND")),
            (1, good),
            (1, report("Eicar-Test-Signature FOUND", infected=2)),
            (0, good.replace(b"----------- SCAN SUMMARY -----------\n", b"")),
            (0, good.replace(b"----------- SCAN SUMMARY -----------\n", b"----------- SCAN SUMMARY -----------\n----------- SCAN SUMMARY -----------\n")),
            (0, good.replace(b"stdout", b"stdin")+b"stdin: OK\n"),
            (0, good+b"\xff"),
            (0, good+b"\x1b"),
            (0, report(known=0)),
            (0, good.replace(b"Known viruses: 3628216", b"Known viruses: -1")),
            (0, b"x"*65537),
        ]:
            with self.subTest(code=code, output=output[:100]):
                self.check(code, output, Verdict.ERROR, Reason.INVALID_REPORT)

    def test_alert_configuration(self):
        command = build_isolated_command(ScannerLimits(), "nexus-scan-"+"a"*32+".service")
        for flag in ("--heuristic-alerts=yes", "--alert-encrypted=yes",
                     "--alert-broken=yes", "--alert-exceeds-max=yes"):
            self.assertIn(flag, command)
        self.assertIn("--max-files=1000", command)


if __name__ == "__main__":
    unittest.main()
