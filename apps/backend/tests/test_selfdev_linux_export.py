"""Opt-in real Linux UID/GID test of the worker summary exchange.

Run only in a disposable privileged Linux test environment. No live NEXUS
state, installation, candidate execution or network is involved.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import pytest

from nexus import selfdev_worker_results

WORKER = 61002
MAINTENANCE = 61000
APPLICATION = 61001
READERS = 61003

pytestmark = pytest.mark.skipif(
    sys.platform != 'linux' or os.geteuid() != 0
    or os.environ.get('NEXUS_TEST_LINUX_UIDS') != '1',
    reason='Requires explicit opt-in in a disposable privileged Linux test environment',
)

PROBE = '''
import json, os, sys
sys.path.insert(0, sys.argv[1])
from nexus.selfdev_worker_results import publish_results, read_results
from pathlib import Path
root = Path(sys.argv[2])
mode = sys.argv[3]
result = {'uids': list(os.getresuid()), 'groups': os.getgroups()}
rows = json.loads(sys.argv[4])
try:
    if mode == 'publish':
        publish_results(rows, worker_uid=61002, root=root, authorize=lambda: None)
        result['ok'] = True
    elif mode == 'read':
        result['rows'] = read_results(worker_uid=61002, root=root)
        result['ok'] = True
    elif mode == 'write':
        fd = os.open(root/'recent.json', os.O_WRONLY | os.O_NOFOLLOW)
        os.close(fd)
        result['ok'] = True
    else:
        raise ValueError('Unknown test operation')
except PermissionError:
    result['ok'] = False
print(json.dumps(result))
'''


@pytest.fixture
def exchange():
    with TemporaryDirectory(prefix='nexus-export-uid-test-', dir='/var/lib') as directory:
        root = Path(directory)
        root.chmod(0o755)
        package = root/'nexus'
        package.mkdir(mode=0o755)
        (package/'__init__.py').touch(mode=0o644)
        source = Path(selfdev_worker_results.__file__).parent
        for name in ('selfdev_worker_results', 'selfdev_startup_summary', 'selfdev_startup',
                     'selfdev_diagnostics', 'selfdev_environment', 'selfdev_validation_plan'):
            target = package/(name+'.py')
            shutil.copyfile(source/target.name, target)
            target.chmod(0o644)
        export = root/'export'
        export.mkdir(mode=0o750)
        os.chown(export, WORKER, READERS)
        export.chmod(0o2750)
        yield root, export


def probe(exchange, uid, groups, mode, rows):
    root, export = exchange
    process = subprocess.run(
        [sys.executable, '-I', '-B', '-c', PROBE, str(root), str(export), mode, json.dumps(rows)],
        cwd=root, user=uid, group=uid, extra_groups=groups,
        capture_output=True, text=True, timeout=10, check=True,
    )
    result = json.loads(process.stdout)
    assert result['uids'] == [uid]*3 and result['groups'] == groups
    return result


def test_worker_publish_maintenance_read_and_agent_denial(exchange):
    rows = [dict(session='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee', revision='a'*40,
                 state='incomplete', started='2026-12-01T12:00:00+00:00',
                 ended='2026-12-01T12:00:01+00:00', checks={'backend': 'passed'})]
    assert probe(exchange, WORKER, [], 'publish', rows)['ok']
    info = (exchange[1]/'recent.json').stat()
    assert info.st_uid == WORKER and info.st_gid == READERS and info.st_mode & 0o777 == 0o640
    assert probe(exchange, MAINTENANCE, [READERS], 'read', [])['rows'] == rows
    assert not probe(exchange, MAINTENANCE, [READERS], 'write', [])['ok']
    assert not probe(exchange, MAINTENANCE, [READERS], 'publish', rows)['ok']
    assert not probe(exchange, APPLICATION, [], 'read', [])['ok']
    assert not probe(exchange, APPLICATION, [], 'write', [])['ok']
    assert not probe(exchange, APPLICATION, [], 'publish', rows)['ok']
    (exchange[1]/'recent.json').chmod(0o666)
    assert not probe(exchange, MAINTENANCE, [READERS], 'read', [])['ok']
