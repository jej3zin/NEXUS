import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('native_preflight', Path(__file__).with_name('native-preflight.py'))
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class HostReportTests(unittest.TestCase):
    def setUp(self):
        self.info = SimpleNamespace(f_flag=0, f_frsize=4096, f_bavail=262144,
                                    f_files=100000, f_favail=4096)
        self.files = {'/proc/1/comm': 'systemd', '/sys/fs/cgroup/cgroup.controllers': 'cpu memory pids'}
        for target, kwargs in (
            ('sys.platform', {'new': 'linux'}),
            ('sys.version_info', {'new': (3, 12)}),
            ('os.getresuid', {'return_value': (1000,) * 3}),
            ('os.statvfs', {'return_value': self.info}),
            ('executable', {'return_value': True}),
            ('text_file', {'side_effect': self.files.__getitem__}),
            ('run_probe', {'return_value': True}),
        ):
            module = preflight
            parts = target.split('.')
            if len(parts) == 2:
                module = getattr(module, parts[0])
            patcher = patch.object(module, parts[-1], **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_ready_is_not_operational_attestation(self):
        result = preflight.host_report()
        self.assertTrue(result['host_prerequisites_met'])
        self.assertFalse(result['sandbox_verified'])
        self.assertFalse(result['service_activation_verified'])
        self.assertFalse(result['job_provisioning_verified'])

    def test_root_never_probes_namespace(self):
        preflight.os.getresuid.return_value = (0,) * 3
        result = preflight.host_report()
        self.assertFalse(result['host_prerequisites_met'])
        self.assertEqual(result['checks']['user_namespace_probe'], 'blocked')
        self.assertNotIn('/usr/bin/unshare', [call.args[0][0] for call in preflight.run_probe.call_args_list])

    def test_missing_bwrap(self):
        preflight.executable.side_effect = lambda name: name != 'bwrap'
        self.assertEqual(preflight.host_report()['checks']['executable_bwrap'], 'blocked')
        self.assertFalse(preflight.host_report()['host_prerequisites_met'])

    def test_missing_systemd_does_not_contact_bus(self):
        self.files['/proc/1/comm'] = 'supervisord'
        result = preflight.host_report()
        self.assertEqual(result['checks']['systemd_running'], 'blocked')
        self.assertNotIn('/usr/bin/systemctl', [call.args[0][0] for call in preflight.run_probe.call_args_list])

    def test_missing_controller(self):
        self.files['/sys/fs/cgroup/cgroup.controllers'] = 'cpu memory'
        self.assertEqual(preflight.host_report()['checks']['cgroup_controllers'], 'blocked')

    def test_read_only_filesystem(self):
        self.info.f_flag = preflight.os.ST_RDONLY
        result = preflight.host_report()
        self.assertEqual(result['checks']['cgroup_mount_writable'], 'blocked')
        self.assertEqual(result['checks']['state_filesystem_minimum'], 'blocked')

    def test_insufficient_disk(self):
        self.info.f_bavail -= 1
        self.assertEqual(preflight.host_report()['checks']['state_filesystem_minimum'], 'blocked')

    def test_insufficient_inodes(self):
        self.info.f_favail -= 1
        self.assertEqual(preflight.host_report()['checks']['state_filesystem_minimum'], 'blocked')

    def test_failed_probe(self):
        preflight.run_probe.return_value = False
        result = preflight.host_report()
        self.assertEqual(result['checks']['user_namespace_probe'], 'blocked')
        self.assertEqual(result['checks']['systemd_running'], 'blocked')

    def test_unreadable_filesystem(self):
        preflight.os.statvfs.side_effect = OSError('unavailable')
        self.assertEqual(preflight.host_report()['checks']['state_filesystem_minimum'], 'unavailable')


if __name__ == '__main__':
    unittest.main()
