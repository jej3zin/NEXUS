#!/usr/bin/env python3
"""Stage the minimal reviewed maintenance release from local Git blobs.

No source imports, checkout, network, installation or service activation.
The supplied commit must have been independently reviewed.
"""
import argparse
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import subprocess

MODULES = (
    '__init__', 'guardian', 'schema_objects', 'selfdev_artifact_retention',
    'selfdev_availability', 'selfdev_boundary', 'selfdev_dependency_manifest',
    'selfdev_dependency_preflight', 'selfdev_diagnostics', 'selfdev_disk_budget',
    'selfdev_environment', 'selfdev_job_cleanup', 'selfdev_offline_prepare',
    'selfdev_prepare_entry', 'selfdev_process', 'selfdev_runtime_identity',
    'selfdev_snapshot', 'selfdev_startup', 'selfdev_startup_admission',
    'selfdev_startup_artifacts', 'selfdev_startup_bridge', 'selfdev_startup_daemon',
    'selfdev_startup_fullstack', 'selfdev_startup_integrity', 'selfdev_startup_provision',
    'selfdev_startup_runner', 'selfdev_startup_service', 'selfdev_startup_summary',
    'selfdev_validation_plan', 'selfdev_validation_worker', 'selfdev_worker_budget',
    'selfdev_worker_entry', 'selfdev_worker_lease', 'selfdev_worker_results',
    'selfdev_worker_trigger', 'selfdev_workspace_scope',
)
FILES = {f'apps/backend/nexus/{name}.py': f'opt/nexus-maintenance/backend/nexus/{name}.py'
         for name in MODULES}
FILES.update({f'scripts/maintenance/{name}': f'opt/nexus-maintenance/{name}'
              for name in ('launch.py', 'launch-worker.py', 'launch-prepare.py', 'launch-cleanup.py')})
FILES.update({f'scripts/maintenance/{name}': f'etc/systemd/system/{name}'
              for name in ('nexus-maintenance.service', 'nexus-validation-worker.service',
                           'nexus-validation-worker.path')})
FILES.update({f'scripts/maintenance/nexus-maintenance.{kind}.conf': f'etc/{kind}.d/nexus-maintenance.conf'
              for kind in ('sysusers', 'tmpfiles')})
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024


def git(repository, *args):
    return subprocess.run(['/usr/bin/git', '-C', str(repository), '-c', 'protocol.allow=never', *args],
                          env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'GIT_CONFIG_NOSYSTEM': '1',
                               'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_NO_REPLACE_OBJECTS': '1',
                               'GIT_NO_LAZY_FETCH': '1', 'GIT_TERMINAL_PROMPT': '0'},
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=15, check=True).stdout


def read_release(repository, revision):
    if not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision):
        raise ValueError('Expected full reviewed commit ID')
    repository = Path(repository).resolve(strict=True)
    if git(repository, 'rev-parse', '--verify', revision + '^{commit}').strip() != revision.encode('ascii'):
        raise ValueError('Reviewed ID must identify an exact commit')
    tree = git(repository, 'ls-tree', '-r', '-z', '-l', revision, '--', *sorted(FILES))
    files, total = {}, 0
    for item in tree.split(b'\0'):
        if not item:
            continue
        metadata, path = item.decode('ascii').split('\t', 1)
        mode, kind, oid, size = metadata.split()
        if (path not in FILES or path in files or kind != 'blob' or mode not in ('100644', '100755')
                or not re.fullmatch(r'[0-9a-f]{%d}' % len(revision), oid) or not size.isdecimal()
                or not 0 < int(size) <= MAX_FILE):
            raise ValueError('Unsafe or oversized release entry')
        total += int(size)
        if total > MAX_TOTAL:
            raise ValueError('Release byte budget exceeded')
        data = git(repository, 'cat-file', 'blob', oid)
        raw = b'blob ' + str(len(data)).encode('ascii') + b'\0' + data
        hash_blob = sha1 if len(oid) == 40 else sha256
        if len(data) != int(size) or hash_blob(raw).hexdigest() != oid:
            raise ValueError('Git blob differs from selected tree')
        files[path] = data
    if set(files) != set(FILES):
        raise ValueError('Incomplete maintenance release')
    return files


def stage_release(repository, revision, destination):
    if os.getuid() == 0 or os.getresuid() != (os.getuid(),) * 3:
        raise PermissionError('Stage as an ordinary, non-root user')
    destination = Path(destination)
    if (not destination.is_absolute() or destination.parent.resolve(strict=True) != destination.parent
            or destination.name in ('', '.', '..')):
        raise ValueError('Expected canonical absolute staging destination')
    info = destination.parent.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise PermissionError('Staging parent must be owned by the staging user and protected')
    files = read_release(repository, revision)
    # No overwrite or reuse, even if a previous preparation failed.
    destination.mkdir(mode=0o700)
    entries = {}
    for source, data in sorted(files.items()):
        relative = FILES[source]
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
        entries[relative] = {'source': source, 'sha256': sha256(data).hexdigest(), 'bytes': len(data)}
    manifest = {'schema': 1, 'revision': revision, 'files': entries, 'installed': False,
                'approval_granted': False}
    data = (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode('ascii')
    fd = os.open(destination/'release-manifest.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
    return {'revision': revision, 'files': len(entries), 'manifest_sha256': sha256(data).hexdigest(),
            'installed': False, 'approval_granted': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', required=True)
    parser.add_argument('--reviewed-commit', required=True)
    parser.add_argument('--destination', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(stage_release(args.repository, args.reviewed_commit, args.destination), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
