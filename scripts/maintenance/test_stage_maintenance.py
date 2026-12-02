"""Local Git fixtures; source blobs are never executed."""
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('stage_maintenance', Path(__file__).with_name('stage-maintenance.py'))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)


@unittest.skipUnless(Path('/usr/bin/git').is_file() and os.getuid() != 0,
                     'Run as ordinary user with local Git')
class StageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repository = self.root/'repo'
        self.repository.mkdir()
        self.git('init', '-q')
        for source in stage.FILES:
            target = self.repository/source
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(('fixture only: '+source+'\n').encode())
        self.revision = self.commit()

    def git(self, *args):
        return subprocess.run(['/usr/bin/git', '-C', str(self.repository), '-c', 'user.name=Fixture',
                               '-c', 'user.email=fixture@example.invalid', *args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10).stdout

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD').decode().strip()

    def test_exact_commit_not_worktree_and_no_execution(self):
        first = next(iter(stage.FILES))
        original = (self.repository/first).read_bytes()
        (self.repository/first).write_text('raise RuntimeError("must not execute")')
        (self.repository/'unreviewed-secret').write_text('not included')
        destination = self.root/'release'
        report = stage.stage_release(self.repository, self.revision, destination)
        manifest_bytes = (destination/'release-manifest.json').read_bytes()
        manifest = json.loads(manifest_bytes)
        self.assertEqual(report['manifest_sha256'], sha256(manifest_bytes).hexdigest())
        self.assertEqual(manifest['revision'], self.revision)
        self.assertEqual(set(manifest['files']), set(stage.FILES.values()))
        self.assertEqual((destination/stage.FILES[first]).read_bytes(), original)
        for relative, row in manifest['files'].items():
            file = destination/relative
            self.assertEqual(sha256(file.read_bytes()).hexdigest(), row['sha256'])
            self.assertEqual(file.stat().st_mode & 0o077, 0)
        self.assertFalse(report['installed'])
        self.assertFalse(report['approval_granted'])
        self.assertFalse((destination/'unreviewed-secret').exists())
        self.assertEqual(destination.stat().st_mode & 0o077, 0)

    def test_existing_destination_denied(self):
        destination = self.root/'release'
        destination.mkdir()
        (destination/'keep').write_text('original')
        with self.assertRaises(FileExistsError):
            stage.stage_release(self.repository, self.revision, destination)
        self.assertEqual((destination/'keep').read_text(), 'original')

    def test_missing_file_denied_before_staging(self):
        (self.repository/next(iter(stage.FILES))).unlink()
        revision = self.commit()
        with self.assertRaises(ValueError):
            stage.stage_release(self.repository, revision, self.root/'release')
        self.assertFalse((self.root/'release').exists())

    def test_symlink_denied(self):
        target = self.repository/next(iter(stage.FILES))
        target.unlink()
        target.symlink_to('/etc/passwd')
        revision = self.commit()
        with self.assertRaises(ValueError):
            stage.stage_release(self.repository, revision, self.root/'release')
        self.assertFalse((self.root/'release').exists())

    def test_tag_and_symbolic_ref_denied(self):
        for revision in ('HEAD', 'master', self.revision[:12]):
            with self.assertRaises(ValueError):
                stage.stage_release(self.repository, revision, self.root/'release')

    def test_large_blob_denied(self):
        (self.repository/next(iter(stage.FILES))).write_bytes(b'x'*(stage.MAX_FILE+1))
        revision = self.commit()
        with self.assertRaises(ValueError):
            stage.stage_release(self.repository, revision, self.root/'release')
        self.assertFalse((self.root/'release').exists())

    def test_unsafe_parent_denied(self):
        parent = self.root/'public'
        parent.mkdir(mode=0o777)
        parent.chmod(0o777)
        with self.assertRaises(PermissionError):
            stage.stage_release(self.repository, self.revision, parent/'release')


if __name__ == '__main__':
    unittest.main()
