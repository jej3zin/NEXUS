"""Explicit cleanup of a completed, exported job; never an agent tool.

Requires a quiescent dedicated worker service and stable private directories.
No automatic retention, journal deletion or cleanup of abandoned preparation.
"""
from pathlib import Path
import os
import re
import shutil
import stat

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_boundary import check_maintenance_boundary
from nexus.selfdev_startup import StartupJournal, TERMINAL
from nexus.selfdev_startup_runner import exclusive_session
from nexus.selfdev_startup_service import StartupService, READ_ACTION
from nexus.selfdev_worker_budget import CGROUP_ROOT, SERVICE, require_worker_budget, _read
from nexus.selfdev_worker_entry import Job, JOBS, STATE, load_job
from nexus.selfdev_worker_results import read_results
from nexus.selfdev_startup_summary import project_reports
from nexus.selfdev_validation_plan import CHECKS

ACTION = 'selfdev.startup.cleanup'
MAX_ENTRIES = 500_000
MAX_DEPTH = 64


def require_quiescent():
    require_worker_budget()
    path = CGROUP_ROOT / SERVICE.lstrip('/')
    if _read(path / 'cgroup.procs').split() != [str(os.getpid())]:
        raise PermissionError('Other worker processes remain')
    with os.scandir(path) as entries:
        if any(entry.is_dir(follow_symlinks=False) for entry in entries):
            raise PermissionError('Nested worker cgroup exists')


def _no_mounts(target):
    with open('/proc/self/mountinfo', 'rb') as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('Mount inventory exceeds budget')
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) < 10:
            raise ValueError('Invalid mount inventory')
        mount = Path(os.fsdecode(re.sub(rb'\\([0-7]{3})', lambda m: bytes([int(m[1], 8)]), fields[4])))
        if mount == target or target in mount.parents:
            raise PermissionError('Mounted workspace cannot be removed')


def _inspect(target, uid):
    root = target.lstat()
    if not stat.S_ISDIR(root.st_mode) or root.st_uid != uid or root.st_mode & 0o077:
        raise PermissionError('Private completed workspace required')
    _no_mounts(target)
    count = 0

    def walk(path, depth):
        nonlocal count
        if depth > MAX_DEPTH:
            raise ValueError('Cleanup depth exceeded')
        with os.scandir(path) as entries:
            for entry in entries:
                count += 1
                if count > MAX_ENTRIES:
                    raise ValueError('Cleanup entry budget exceeded')
                info = entry.stat(follow_symlinks=False)
                if info.st_uid != uid or info.st_dev != root.st_dev:
                    raise PermissionError('Foreign workspace entry')
                if stat.S_ISDIR(info.st_mode):
                    walk(Path(entry.path), depth + 1)
                elif not (stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)):
                    raise PermissionError('Special workspace entry')
    expected = {check.name for check in CHECKS}
    with os.scandir(target) as entries:
        for entry in entries:
            if entry.name not in expected or not entry.is_dir(follow_symlinks=False):
                raise ValueError('Expected complete one-use workspace layout')
            expected.remove(entry.name)
    if expected:
        raise ValueError('Expected complete one-use workspace layout')
    walk(target, 0)
    return count


def cleanup_completed_job(job, *, guardian):
    """Remove only the approved job tree after checking preserved terminal evidence."""
    if not isinstance(job, Job) or os.getresuid() != (job.worker_uid,) * 3 or job.worker_uid == 0:
        raise PermissionError('Independent worker identity required')
    from nexus.selfdev_startup import _session
    session = _session(job.session)
    if Path(guardian.path) != STATE / 'guardian.db':
        raise PermissionError('Expected worker Guardian')

    def boundary():
        check_maintenance_boundary(maintenance_uid=job.worker_uid, agent_uid=job.application_uid, storage=STATE)

    service = StartupService(guardian, storage=STATE, check_boundary=boundary)
    service.require(READ_ACTION)
    guardian.require(ACTION)
    generation = service._stop_generation()
    epoch = guardian.epoch

    def authorize():
        service.require(READ_ACTION)
        guardian.require(ACTION)
        if service._stop_generation() != generation or guardian.epoch != epoch:
            raise PermissionError('Cleanup authorization changed')
        require_quiescent()

    authorize()
    if JOBS.resolve(strict=True) != JOBS or JOBS == STATE or JOBS in STATE.parents or STATE in JOBS.parents:
        raise PermissionError('Unsafe jobs root')
    info = JOBS.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != job.worker_uid or info.st_mode & 0o077:
        raise PermissionError('Private jobs root required')
    with exclusive_session(service.database) as acquired:
        if not acquired:
            raise PermissionError('Validation journal busy')
        journal = StartupJournal(service.database, initialize=False)
        if journal.running() is not None:
            raise PermissionError('Unresolved running session')
        row = journal.get(session)
        if row['state'] not in TERMINAL or row['revision'] != job.revision:
            raise PermissionError('Completed revision required')
        exported = [{k: v for k, v in report.items() if k != 'diagnostics'}
                    for report in read_results(worker_uid=job.worker_uid)]
        if project_reports([row])[0] not in exported:
            raise PermissionError('Durable exported evidence required')
        target = JOBS / session
        count = _inspect(target, job.worker_uid)
        authorize()
        _no_mounts(target)
        if not shutil.rmtree.avoids_symlink_attacks:
            raise PermissionError('Safe directory removal unavailable')
        shutil.rmtree(target)
        return {'session': session, 'revision': job.revision, 'removed_entries': count + 1}


def main():
    """Explicit administrator-selected cleanup entry, not normal worker startup."""
    os.umask(0o077)
    job = load_job()
    require_quiescent()
    check_maintenance_boundary(maintenance_uid=job.worker_uid, agent_uid=job.application_uid, storage=STATE)
    guardian = RuntimeGuardian(STATE / 'guardian.db', Policy(allowed=frozenset({READ_ACTION, ACTION})))
    result = cleanup_completed_job(job, guardian=guardian)
    print('Completed workspace removed: ' + result['session'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
