"""Opt-in test of declarative provisioning in an isolated filesystem root."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0
                     and os.environ.get('NEXUS_TEST_LINUX_UIDS') == '1'
                     and all(shutil.which(name) for name in ('systemd-sysusers', 'systemd-tmpfiles')),
                     'Requires disposable privileged Linux with systemd tools and explicit opt-in')
class ProvisionTemplatesTests(unittest.TestCase):
    def test_isolated_root_and_kernel_permissions(self):
        with TemporaryDirectory(prefix='nexus-provision-test-') as directory:
            root = Path(directory)
            root.chmod(0o755)
            for name in ('etc/sysusers.d', 'etc/tmpfiles.d', 'var/lib', 'opt'):
                (root/name).mkdir(parents=True, mode=0o755)
            (root/'etc/passwd').write_text('root:x:0:0:root:/root:/bin/bash\napp:x:2000:2000:Application:/home/app:/bin/bash\n')
            (root/'etc/group').write_text('root:x:0:\napp:x:2000:\n')
            (root/'etc/shadow').write_text('root:!*:0:0:99999:7:::\napp:!*:0:0:99999:7:::\n')
            for kind in ('sysusers', 'tmpfiles'):
                shutil.copyfile(HERE/f'nexus-maintenance.{kind}.conf', root/f'etc/{kind}.d/nexus-maintenance.conf')

            def provision():
                for name, args in (('systemd-sysusers', []), ('systemd-tmpfiles', ['--create'])):
                    subprocess.run([shutil.which(name), f'--root={root}', *args, 'nexus-maintenance.conf'],
                                   check=True, capture_output=True, text=True, timeout=20)

            provision()
            passwd = (root/'etc/passwd').read_text()
            group = (root/'etc/group').read_text()
            users = {line.split(':')[0]: int(line.split(':')[2]) for line in passwd.splitlines()}
            groups = {parts[0]: (int(parts[2]), set(filter(None, parts[3].split(','))))
                      for parts in (line.split(':') for line in group.splitlines())}
            maint, worker = 'nexus-maintenance', 'nexus-validation-worker'
            client, config = 'nexus-maintenance-client', 'nexus-maintenance-config'
            requests, results = 'nexus-validation-requests', 'nexus-validation-results'
            self.assertEqual(set(users), {'root', 'app', maint, worker})
            self.assertEqual(len({users[maint], users[worker], 0, 2000}), 4)
            self.assertEqual(groups[client][1], {maint, worker})
            self.assertEqual(groups[config][1], {maint, worker})
            self.assertEqual(groups[requests][1], {worker})
            self.assertEqual(groups[results][1], {maint})
            paths = {
                'etc/nexus-maintenance': (0o750, 'root', config),
                'opt/nexus-maintenance': (0o750, 'root', config),
                'opt/nexus-validation-worker': (0o750, 'root', config),
                'var/lib/nexus-validation-jobs': (0o700, worker, worker),
                'var/lib/nexus-validation-requests': (0o2750, maint, requests),
                'var/lib/nexus-validation-results': (0o2750, worker, results),
            }
            for path, (mode, owner, gid) in paths.items():
                info = (root/path).stat()
                self.assertEqual((stat.S_IMODE(info.st_mode), info.st_uid, info.st_gid),
                                 (mode, users[owner], groups[gid][0]))
            sentinel = root/'var/lib/nexus-validation-jobs/existing-fixture'
            sentinel.write_bytes(b'keep synthetic data')
            sentinel.chmod(0o600)
            before = sentinel.stat()
            provision()
            self.assertEqual((root/'etc/passwd').read_text(), passwd)
            self.assertEqual((root/'etc/group').read_text(), group)
            self.assertEqual(sentinel.read_bytes(), b'keep synthetic data')
            after = sentinel.stat()
            self.assertEqual((after.st_ino, after.st_uid, after.st_gid, after.st_mode),
                             (before.st_ino, before.st_uid, before.st_gid, before.st_mode))
            # Use the actual unit primary groups and the supplementary groups
            # from the isolated account database, not the host NSS database.
            def access(name, primary, extra):
                probe = ('import json,os,sys; print(json.dumps(['
                         '[os.access(p,os.R_OK|os.X_OK),os.access(p,os.W_OK|os.X_OK)] '
                         'for p in sys.argv[1:]]))')
                child = subprocess.run([sys.executable, '-I', '-B', '-c', probe,
                                       *[str(root/path) for path in paths]],
                                       user=users[name], group=groups[primary][0],
                                       extra_groups=[groups[g][0] for g in extra],
                                       capture_output=True, text=True, timeout=10, check=True)
                return json.loads(child.stdout)

            self.assertEqual(access(maint, client, [config, results]),
                             [[True, False]]*3 + [[False, False], [True, True], [True, False]])
            self.assertEqual(access(worker, worker, [client, config, requests]),
                             [[True, False]]*3 + [[True, True], [True, False], [True, True]])
            self.assertEqual(access('app', 'app', [client]), [[False, False]]*6)


if __name__ == '__main__':
    unittest.main()
