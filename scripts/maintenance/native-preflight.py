#!/usr/bin/env python3
"""Read-only host prerequisites for independent NEXUS maintenance.

Run as the ordinary application user, before any service provisioning.
A successful result is not an authorization or a sandbox attestation.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

COMMANDS = ('bwrap', 'prlimit', 'unshare', 'systemctl', 'systemd-analyze', 'true')
CONTROLLERS = {'cpu', 'memory', 'pids'}
MIN_BYTES = 1024**3
MIN_INODES = 4096


def executable(name):
    path = Path('/usr/bin') / name
    return path.is_file() and os.access(path, os.X_OK)


def text_file(path):
    with Path(path).open('r', encoding='ascii') as stream:
        return stream.read(4096).strip()


def run_probe(argv):
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5, check=False,
                              env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def host_report():
    checks = {}

    def record(name, callback):
        try:
            checks[name] = 'ok' if callback() else 'blocked'
        except (OSError, ValueError, RuntimeError):
            checks[name] = 'unavailable'

    record('linux', lambda: sys.platform == 'linux')
    record('python_3_12', lambda: sys.version_info >= (3, 12))
    record('ordinary_user', lambda: os.getresuid()[0] > 0 and len(set(os.getresuid())) == 1)
    for name in COMMANDS:
        record('executable_' + name, lambda name=name: executable(name))
    record('systemd_pid1', lambda: text_file('/proc/1/comm') == 'systemd')
    record('systemd_running', lambda: checks['systemd_pid1'] == 'ok'
           and checks['executable_systemctl'] == 'ok'
           and run_probe(['/usr/bin/systemctl', '--system', 'is-system-running']))
    record('cgroup_v2', lambda: bool(text_file('/sys/fs/cgroup/cgroup.controllers')))
    record('cgroup_controllers', lambda: CONTROLLERS <= set(text_file('/sys/fs/cgroup/cgroup.controllers').split()))
    record('cgroup_mount_writable', lambda: not (os.statvfs('/sys/fs/cgroup').f_flag & os.ST_RDONLY))
    record('user_namespace_probe', lambda: checks['ordinary_user'] == 'ok'
           and checks['executable_unshare'] == 'ok' and checks['executable_true'] == 'ok'
           and run_probe(['/usr/bin/unshare', '--user', '--map-root-user', '--', '/usr/bin/true']))

    def disk_ready():
        info = os.statvfs('/var/lib')
        return (not info.f_flag & os.ST_RDONLY and info.f_frsize > 0
                and info.f_bavail * info.f_frsize >= MIN_BYTES and info.f_files > 0
                and info.f_favail >= MIN_INODES)

    record('state_filesystem_minimum', disk_ready)
    return {'schema': 1, 'checks': checks,
            'host_prerequisites_met': all(value == 'ok' for value in checks.values()),
            'service_activation_verified': False, 'sandbox_verified': False,
            'job_provisioning_verified': False}


def main():
    report = host_report()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report['host_prerequisites_met'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
