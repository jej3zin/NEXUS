import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from release_preflight import inspect


class ReleasePreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def populate(self):
        self.write("apps/backend/nexus/main.py", 'VERSION = "1.1.0"\n')
        self.write("apps/desktop/src/health.ts", 'return v.version === "1.1.0";\n')
        self.write("apps/backend/pyproject.toml", '[project]\nversion="1.1.0"\n')
        self.write("apps/desktop/package.json", json.dumps({"version":"1.1.0"}))
        self.write("apps/desktop/src-tauri/Cargo.toml", '[package]\nversion="1.1.0"\n')
        self.write("apps/desktop/src-tauri/tauri.conf.json", json.dumps({"version":"1.1.0"}))
        self.write("apps/backend/uv.lock", 'version=1\n[[package]]\nname="nexus-backend"\nversion="1.1.0"\n')
        self.write("apps/desktop/src-tauri/Cargo.lock", 'version=4\n[[package]]\nname="nexus-desktop"\nversion="1.1.0"\n')
        self.write("apps/desktop/package-lock.json", json.dumps({"lockfileVersion":3,"packages":{"":{"version":"1.1.0"}}}))

    def test_missing_files_block(self):
        self.assertEqual(len(inspect(self.root)), 9)

    def test_consistent_files(self):
        self.populate()
        self.assertEqual(inspect(self.root), [])

    def test_mismatched_version_and_lock(self):
        self.populate()
        self.write("apps/desktop/package.json", '{"version":"0.1.0"}')
        self.write("apps/backend/uv.lock", 'version=1\npackage=[]\n')
        self.assertEqual(len(inspect(self.root)), 2)

    def test_runtime_version_mismatch(self):
        self.populate()
        self.write("apps/backend/nexus/main.py", 'VERSION = "0.1.0"\n')
        self.write("apps/desktop/src/health.ts", 'return v.version === "0.1.0";\n')
        self.assertEqual(len(inspect(self.root)), 2)

    def test_malformed_lock(self):
        self.populate()
        self.write("apps/desktop/package-lock.json", "{")
        self.assertEqual(len(inspect(self.root)), 1)

    def test_symlink_rejected(self):
        self.populate()
        path = self.root / "apps/desktop/package-lock.json"
        other = path.with_name("other.json")
        path.rename(other)
        path.symlink_to(other)
        self.assertEqual(len(inspect(self.root)), 1)


if __name__ == "__main__":
    unittest.main()
