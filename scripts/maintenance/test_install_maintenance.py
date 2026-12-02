"""Disposable alternate-root tests; never install on the actual host."""
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).parent


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE/filename)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


installer = module('installer', 'install-maintenance.py')
stager = module('stager', 'stage-maintenance.py')


class InventoryTests(unittest.TestCase):
    def test_inventory_matches_stager(self):
        self.assertEqual(installer.FILES, {v: k for k, v in stager.FILES.items()})
        self.assertEqual(len(installer.FILES), 45)


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0
                     and os.environ.get('NEXUS_TEST_LINUX_UIDS') == '1',
                     'Requires disposable privileged Linux and explicit opt-in')
class InstallationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='nexus-install-test-')
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        base.chmod(0o755)
        self.root, self.stage = base/'root', base/'stage'
        self.root.mkdir(mode=0o755)
        self.stage.mkdir(mode=0o700)
        for name in ('opt/nexus-maintenance', 'etc/systemd/system', 'etc/sysusers.d', 'etc/tmpfiles.d'):
            (self.root/name).mkdir(parents=True, mode=0o755)
        runtime = self.root/'opt/nexus-maintenance'
        self.gid = 61003
        os.chown(runtime, 0, self.gid)
        runtime.chmod(0o750)
        self.revision = 'a'*40
        self.manifest = {'schema': 1, 'revision': self.revision, 'files': {},
                         'installed': False, 'approval_granted': False}
        for path, source in installer.FILES.items():
            target = self.stage/path
            target.parent.mkdir(parents=True, exist_ok=True)
            data = ('synthetic non-executable fixture: '+source+'\n').encode()
            target.write_bytes(data)
            self.manifest['files'][path] = {'source': source, 'sha256': sha256(data).hexdigest(), 'bytes': len(data)}
        self.approve()

    def approve(self, raw=None):
        if raw is None:
            raw = json.dumps(self.manifest, sort_keys=True).encode('ascii')
        (self.stage/'release-manifest.json').write_bytes(raw)
        self.digest = sha256(raw).hexdigest()

    def install(self):
        return installer.install_release(self.stage, self.revision, self.digest, config_gid=self.gid, root=self.root)

    def assert_no_runtime(self):
        self.assertEqual(list((self.root/'opt/nexus-maintenance').iterdir()), [])

    def test_install_and_access(self):
        report = self.install()
        self.assertEqual(report['files'], 45)
        self.assertTrue(report['files_installed'])
        self.assertFalse(report['services_activated'])
        self.assertFalse(report['approval_granted'])
        for path in installer.FILES:
            target = self.root/path
            self.assertEqual(target.read_bytes(), (self.stage/path).read_bytes())
            info = target.stat()
            private = path.startswith('opt/')
            self.assertEqual((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)),
                             (0, self.gid if private else 0, 0o640 if private else 0o644))
        target = self.root/'opt/nexus-maintenance/launch.py'
        probe = 'import os,sys; print(os.access(sys.argv[1],os.R_OK),os.access(sys.argv[1],os.W_OK))'
        for groups, expected in (([self.gid], 'True False'), ([], 'False False')):
            result = subprocess.run([sys.executable, '-I', '-B', '-c', probe, str(target)],
                                    user=61001, group=61001, extra_groups=groups, check=True,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.stdout.strip(), expected)
        with self.assertRaises(PermissionError):
            self.install()

    def test_digest_mismatch(self):
        self.digest = 'b'*64
        with self.assertRaises(PermissionError):
            self.install()
        self.assert_no_runtime()

    def test_modified_file(self):
        (self.stage/next(iter(installer.FILES))).write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.install()
        self.assert_no_runtime()

    def test_extra_path_in_manifest(self):
        self.manifest['files']['../../etc/passwd'] = {'source': 'other', 'sha256': 'a'*64, 'bytes': 1}
        self.approve()
        with self.assertRaises(ValueError):
            self.install()
        self.assert_no_runtime()

    def test_duplicate_manifest_key(self):
        self.approve(b'{"schema":1,' + json.dumps(self.manifest).encode('ascii')[1:])
        with self.assertRaises(ValueError):
            self.install()
        self.assert_no_runtime()

    def test_staged_symlink(self):
        target = self.stage/next(iter(installer.FILES))
        target.unlink()
        target.symlink_to('/etc/passwd')
        with self.assertRaises(OSError):
            self.install()
        self.assert_no_runtime()

    def test_existing_unit_not_overwritten(self):
        path = self.root/'etc/systemd/system/nexus-maintenance.service'
        path.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            self.install()
        self.assertEqual(path.read_bytes(), b'original')
        self.assert_no_runtime()

    def test_writable_target_ancestor(self):
        (self.root/'etc/systemd/system').chmod(0o777)
        with self.assertRaises(PermissionError):
            self.install()
        self.assert_no_runtime()

    def test_symlink_target_directory(self):
        path = self.root/'etc/tmpfiles.d'
        path.rmdir()
        path.symlink_to(self.stage, target_is_directory=True)
        with self.assertRaises(OSError):
            self.install()
        self.assert_no_runtime()


if __name__ == '__main__':
    unittest.main()
