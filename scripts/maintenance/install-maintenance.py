#!/usr/bin/env python3
"""Install an independently reviewed maintenance package on a fresh host.

Run only a trusted administrator-owned copy with Python isolated mode.
No Git, network, source imports, account changes, service activation or upgrades.
"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

# Independent fixed destination contract. Never use paths supplied by a package
# as installation instructions. Keep this inventory in sync with the staging tool.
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
FILES = {f'opt/nexus-maintenance/backend/nexus/{name}.py': f'apps/backend/nexus/{name}.py'
         for name in MODULES}
FILES.update({f'opt/nexus-maintenance/{name}': f'scripts/maintenance/{name}'
              for name in ('launch.py', 'launch-worker.py', 'launch-prepare.py', 'launch-cleanup.py')})
FILES.update({f'etc/systemd/system/{name}': f'scripts/maintenance/{name}'
              for name in ('nexus-maintenance.service', 'nexus-validation-worker.service',
                           'nexus-validation-worker.path')})
FILES.update({f'etc/{kind}.d/nexus-maintenance.conf': f'scripts/maintenance/nexus-maintenance.{kind}.conf'
              for kind in ('sysusers', 'tmpfiles')})
MAX_MANIFEST = 64 * 1024
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def directory(root, parts=(), *, protected=False):
    """Walk only real directories by descriptor, never follow symlinks."""
    fd = os.open(root, DIR_FLAGS)
    try:
        for part in ('', *parts):
            if part:
                child = os.open(part, DIR_FLAGS, dir_fd=fd)
                os.close(fd)
                fd = child
            info = os.fstat(fd)
            if protected and (info.st_uid != 0 or info.st_mode & 0o022):
                raise PermissionError('Installation ancestor is not root-controlled')
        yield fd
    finally:
        os.close(fd)


def read_file(root, name, limit):
    parts = Path(name).parts
    with directory(root, parts[:-1]) as fd:
        handle = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(handle, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or not 0 < before.st_size <= limit:
                raise ValueError('Unsafe or oversized staged file')
            data = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
            if (len(data) != before.st_size or (before.st_size, before.st_ctime_ns, before.st_mtime_ns)
                    != (after.st_size, after.st_ctime_ns, after.st_mtime_ns)):
                raise ValueError('Staged file changed while reading')
            return data


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate manifest field')
        result[key] = value
    return result


def reviewed_bytes(stage, revision, expected_manifest_sha256):
    if not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision):
        raise ValueError('Expected exact reviewed commit ID')
    if not re.fullmatch(r'[0-9a-f]{64}', expected_manifest_sha256):
        raise ValueError('Expected independently reviewed manifest digest')
    stage = Path(stage)
    if not stage.is_absolute() or stage.resolve(strict=True) != stage:
        raise ValueError('Expected canonical staging directory')
    raw = read_file(stage, 'release-manifest.json', MAX_MANIFEST)
    if sha256(raw).hexdigest() != expected_manifest_sha256:
        raise PermissionError('Manifest differs from approved digest')
    manifest = json.loads(raw.decode('ascii'), object_pairs_hook=unique)
    if (not isinstance(manifest, dict) or set(manifest) != {'schema', 'revision', 'files', 'installed', 'approval_granted'}
            or type(manifest['schema']) is not int or manifest['schema'] != 1
            or manifest['revision'] != revision or manifest['installed'] is not False
            or manifest['approval_granted'] is not False or not isinstance(manifest['files'], dict)
            or set(manifest['files']) != set(FILES)):
        raise ValueError('Unexpected release inventory or metadata')
    payload, total = {}, 0
    for path, source in FILES.items():
        row = manifest['files'][path]
        if (not isinstance(row, dict) or set(row) != {'source', 'sha256', 'bytes'} or row['source'] != source
                or not isinstance(row['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', row['sha256'])
                or type(row['bytes']) is not int or not 0 < row['bytes'] <= MAX_FILE):
            raise ValueError('Invalid release entry')
        total += row['bytes']
        if total > MAX_TOTAL:
            raise ValueError('Release byte budget exceeded')
        data = read_file(stage, path, row['bytes'])
        if len(data) != row['bytes'] or sha256(data).hexdigest() != row['sha256']:
            raise ValueError('Staged bytes differ from approved inventory')
        payload[path] = data
    # All copied bytes are held in bounded memory; no reread of user-controlled
    # staging paths after privileged output begins.
    return payload


def install_release(stage, revision, expected_manifest_sha256, *, config_gid, root=Path('/')):
    if os.getresuid() != (0, 0, 0) or type(config_gid) is not int or not 0 < config_gid < 2**32 - 1:
        raise PermissionError('Root installer with separately provisioned config group required')
    payload = reviewed_bytes(stage, revision, expected_manifest_sha256)
    root = Path(root)
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise ValueError('Expected canonical installation root')
    # Production CLI fixes root to /. The alternate root exists only for tests.
    with directory(root, ('opt', 'nexus-maintenance'), protected=True) as fd:
        info = os.fstat(fd)
        if info.st_gid != config_gid or stat.S_IMODE(info.st_mode) != 0o750 or os.listdir(fd):
            raise PermissionError('Expected empty, protected runtime directory')
    for path in FILES:
        if path.startswith('etc/'):
            parts = Path(path).parts
            with directory(root, parts[:-1], protected=True) as fd:
                try:
                    os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise FileExistsError('Existing installation file: ' + path)
    # No chmod/chown of existing directories, no overwrite or automatic rollback.
    for parts in (('opt', 'nexus-maintenance', 'backend'),
                  ('opt', 'nexus-maintenance', 'backend', 'nexus')):
        with directory(root, parts[:-1], protected=True) as parent:
            os.mkdir(parts[-1], 0o700, dir_fd=parent)
            child = os.open(parts[-1], DIR_FLAGS, dir_fd=parent)
            try:
                os.fchown(child, 0, config_gid)
                os.fchmod(child, 0o750)
                os.fsync(child)
            finally:
                os.close(child)
            os.fsync(parent)
    for path, data in sorted(payload.items()):
        private = path.startswith('opt/')
        parts = Path(path).parts
        with directory(root, parts[:-1], protected=True) as parent:
            fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fchown(stream.fileno(), 0, config_gid if private else 0)
                os.fchmod(stream.fileno(), 0o640 if private else 0o644)
                os.fsync(stream.fileno())
            os.fsync(parent)
    return {'revision': revision, 'files': len(payload), 'manifest_sha256': expected_manifest_sha256,
            'files_installed': True, 'services_activated': False, 'approval_granted': False}


def main():
    import grp
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', required=True)
    parser.add_argument('--reviewed-commit', required=True)
    parser.add_argument('--expected-manifest-sha256', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    report = install_release(args.stage, args.reviewed_commit, args.expected_manifest_sha256,
                             config_gid=grp.getgrnam('nexus-maintenance-config').gr_gid)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
