"""Only the synthetic qualification CLI is executable; no production apply."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase


class StorageMigrationFixtureTests(TestCase):
    def run_fixture(self, root, *args):
        script = Path(__file__).resolve().parents[3] / "scripts/qualify_nexus_storage_migration.py"
        env = {"PATH": os.environ.get("PATH", ""), "TMPDIR": str(root),
               "HOME": str(root), "XDG_DATA_HOME": str(root / "unused"),
               "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run([sys.executable, str(script), *args], env=env,
                              capture_output=True, text=True, timeout=30)

    def test_synthetic_crashes_rollback_and_independent_guardian(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = self.run_fixture(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("=== V1.3 R4d SYNTHETIC STORAGE RECOVERY PASS ===", result.stdout)
            lines = [line for line in result.stdout.splitlines()
                     if line.startswith("SYNTHETIC STORAGE EVIDENCE: ")]
            self.assertEqual(len(lines), 1)
            evidence = json.loads(lines[0].split(": ", 1)[1])
            for field in ("synthetic", "source_preserved", "model_preserved",
                          "guardian_revocation_preserved", "staging_child_crash_reaped",
                          "publication_child_crash_reaped", "candidate_rolled_back"):
                self.assertIs(evidence[field], True)
            for field in ("production_qualified", "migration_authorized"):
                self.assertIs(evidence[field], False)
            for field in ("plan_before_sha256", "plan_retry_sha256", "payload_sha256"):
                self.assertRegex(evidence[field], r"^[0-9a-f]{64}$")
            self.assertEqual(list(root.iterdir()), [])

    def test_no_operator_source_or_target_arguments(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            marker = root / "original"
            marker.write_bytes(b"must remain")
            for option in ("--source", "--target", "--apply", "--models-dir", "--guardian-root"):
                with self.subTest(option=option):
                    result = self.run_fixture(root, option, str(marker))
                    self.assertEqual(result.returncode, 2)
                    self.assertNotIn("SYNTHETIC STORAGE EVIDENCE", result.stdout)
                    self.assertEqual(marker.read_bytes(), b"must remain")
                    self.assertEqual(list(root.iterdir()), [marker])
