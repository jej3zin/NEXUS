"""Use disposable storage and synthetic elapsed time, no service startup."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[3] / "scripts/consolidation/endurance_pilot.py"
spec = importlib.util.spec_from_file_location("independence_pilot", path)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


class TestReports(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.written = set()

    def report(self, elapsed, target=72, rounds=1080, final=False):
        pilot.report_due(self.root, self.written, commit="a"*40, duration=target*3600,
                         elapsed=elapsed, rounds=rounds, samples=3000,
                         ranges={"health_seconds": {"max": .2}}, growth=[], final=final)

    def read(self, hours):
        path = self.root / f"endurance-{hours}h.json"
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        return json.loads(path.read_text())

    def test_preflight_reports_all_blockers(self):
        sample = {"disk_free_mib": 8639, "disk_inodes": 1000}
        issues = pilot.endurance_preflight(self.root, sample)
        self.assertEqual(len(issues), 3)
        self.assertIn("1601 MiB", issues[0])
        self.assertIn(pilot.MODEL, issues[1])
        self.assertIn(pilot.EMBED, issues[2])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_manifest_and_space_boundaries(self):
        import hashlib
        sample = {"disk_free_mib": 10240, "disk_inodes": 1000}
        base = self.root / "manifests/registry.ollama.ai/library"
        for name in (pilot.MODEL, pilot.EMBED):
            model, tag = name.split(":")
            (base / model).mkdir(parents=True)
            (base / model / tag).write_bytes(b"fixture")
        self.assertEqual(len(pilot.endurance_preflight(self.root, sample)), 2)
        digest = hashlib.sha256(b"fixture").hexdigest()
        with patch.object(pilot, "DIGEST", digest), patch.object(pilot, "EMBED_DIGEST", digest):
            self.assertEqual(pilot.endurance_preflight(self.root, sample), [])
            sample["disk_inodes"] = 999
            self.assertEqual(len(pilot.endurance_preflight(self.root, sample)), 1)

    def test_preflight_only_never_starts_services(self):
        import sys
        sample = {"disk_free_mib": 8639, "disk_inodes": 1000}
        argv = ["pilot", "--preflight-only", "--expected-commit", "a"*40,
                "--confirm", "--model-store", str(self.root)]
        with patch.object(sys, "argv", argv), patch.object(pilot, "verify_network"), \
             patch.object(pilot, "verify_candidate"), patch.object(pilot.os, "umask"), \
             patch.object(pilot, "resources", return_value=sample), \
             patch.object(pilot.subprocess, "Popen", side_effect=AssertionError("service")):
            with self.assertRaisesRegex(RuntimeError, "prerequisites"):
                pilot.main()

    def test_cumulative(self):
        self.report(28799.999)
        self.assertFalse(self.written)
        self.report(28800, rounds=119)
        self.assertFalse(self.read(8)["workload_met"])
        self.report(86401)
        self.assertEqual(self.read(8)["rounds"], 119)
        self.assertEqual(self.read(24)["status"], "intermediate")
        self.report(259200)
        self.assertEqual(self.written, {8, 24})
        self.report(259201, final=True)
        self.assertEqual(self.written, {8, 24, 72})
        self.assertTrue(self.read(72)["final_integrity_checked"])
        self.assertFalse(self.read(72)["homologated"])

    def test_standalone_and_pause_crossing(self):
        for hours, minimum in [(8, 120), (24, 360)]:
            self.report(hours*3600, target=hours, rounds=minimum, final=True)
            self.assertEqual(self.read(hours)["status"], "completed")
        self.assertEqual(self.written, {8, 24})

    def test_no_overwrite(self):
        path = self.root / "endurance-8h.json"
        path.write_text("preserve")
        with self.assertRaises(FileExistsError):
            self.report(28800)
        self.assertEqual(path.read_text(), "preserve")
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_failure_stages_no_report(self):
        with patch.object(pilot.os, "fsync", side_effect=OSError):
            with self.assertRaises(OSError):
                self.report(28800)
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(self.written)

    def test_short_run_cannot_complete(self):
        with self.assertRaises(RuntimeError):
            self.report(28800, target=8, rounds=119, final=True)
        self.assertFalse(self.written)

    def test_modes(self):
        self.assertEqual(pilot.run_spec(day=True), (86400, 360, "ENDURANCE_24H_PASS"))
        with self.assertRaises(RuntimeError):
            pilot.run_spec(day=True, soak=True)
        self.report(36000, target=0)
        self.assertFalse(self.written)


if __name__ == "__main__":
    unittest.main()
