"""Exercise validator orchestration; tool doubles do not validate the product."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "validate-foundation.sh"


class ValidatorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "commands.log"
        self.env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}",
                        NEXUS_TEST_LOG=str(self.log), NEXUS_TEST_ROOT=str(self.root))
        self.env.pop("CARGO_TARGET_DIR", None)
        for path in ("scripts", "apps/backend/.venv/bin", "apps/desktop/src-tauri"):
            (self.root / path).mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.root / "scripts/validate-foundation.sh")
        for path in ("apps/backend/uv.lock", "apps/desktop/package-lock.json", "apps/desktop/src-tauri/Cargo.lock"):
            (self.root / path).write_text("fixture\n")
        for name in ("uv", "node", "npm", "openssl", "cargo", "tauri-driver", "WebKitWebDriver", "xvfb-run", "xauth"):
            self.tool(self.bin / name)
        self.tool(self.root / "apps/backend/.venv/bin/python")
        for args in (("init", "-q"), ("add", "."), ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def tool(self, path):
        path.write_text('''#!/usr/bin/env bash
set -eu
name=${0##*/}
printf '%s %s\\n' "$name" "$*" >> "$NEXUS_TEST_LOG"
if [[ "$name" == cargo && "${NEXUS_TEST_FAIL_RUST:-}" == 1 ]]; then exit 23; fi
if [[ "$name" == npm && "$*" == "run build" && "${NEXUS_TEST_DRIFT:-}" == 1 ]]; then
    printf 'drift\\n' >> "$NEXUS_TEST_ROOT/apps/desktop/package-lock.json"
fi
''')
        path.chmod(0o700)

    def run_validator(self, *args, **overrides):
        return subprocess.run(["bash", "scripts/validate-foundation.sh", *args], cwd=self.root,
                              env=dict(self.env, **overrides), capture_output=True, text=True)

    def test_native_runs_all_rust_targets_before_smoke(self):
        result = self.run_validator("--native")
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.log.read_text()
        self.assertIn("cargo test --locked --manifest-path src-tauri/Cargo.toml --all-targets", commands)
        self.assertNotIn("chat_stream::tests::", commands)
        self.assertLess(commands.index("cargo test"), commands.index("xvfb-run"))
        self.assertIn("not covered", result.stdout)

    def test_rust_failure_blocks_build_and_smoke(self):
        result = self.run_validator("--native", NEXUS_TEST_FAIL_RUST="1")
        self.assertEqual(result.returncode, 23)
        commands = self.log.read_text()
        self.assertNotIn("npm run tauri", commands)
        self.assertNotIn("xvfb-run", commands)
        self.assertNotIn("Selected Foundation checks passed", result.stdout)

    def test_lock_drift_blocks_success(self):
        result = self.run_validator(NEXUS_TEST_DRIFT="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Selected Foundation checks passed", result.stdout)

    def test_preexisting_lock_drift_blocks_execution(self):
        (self.root / "apps/backend/uv.lock").write_text("changed\n")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())

    def test_default_does_not_claim_native_validation(self):
        result = self.run_validator()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("cargo test", self.log.read_text())
        self.assertIn("not run", result.stdout)


if __name__ == "__main__":
    unittest.main()
