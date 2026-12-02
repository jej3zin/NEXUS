"""Prepare a one-use job from independently approved offline trees.

No package manager, network, subprocess, privileged installation or activation.
Only trusted callers may supply Job, source, bundle and a stable private jobs
root. Failed preparation leaves private partial data for explicit cleanup.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import stat
from time import monotonic
from uuid import UUID

from nexus import selfdev_dependency_manifest as deps
from nexus.selfdev_snapshot import ACTION as SNAPSHOT_ACTION, _directory, prepare_source_workspaces
from nexus.selfdev_validation_plan import CHECKS
from nexus.selfdev_worker_entry import Job

ACTION = 'selfdev.startup.prepare_offline'


@contextmanager
def _open_directory(root, parts):
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _copy_file(source, name, target, spec, budget, poll):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source)
    with os.fdopen(fd, 'rb', buffering=0) as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_mode & 0o7000
                or before.st_size > min(deps.MAX_FILE, budget[0])):
            raise ValueError('Unsafe dependency file or exceeded copy budget')
        budget[0] -= before.st_size
        mode = 0o700 if spec.endswith(':x') else 0o600
        dest = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
        with os.fdopen(dest, 'wb') as output:
            remaining = before.st_size
            while remaining:
                poll()
                data = stream.read(min(remaining, 1024 * 1024))
                if not data:
                    raise ValueError('Dependency changed during copy')
                output.write(data)
                remaining -= len(data)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('Dependency changed during copy')


def _copy_tree(bundle, workspace, group, entries, *, authorize):
    prefix = Path(deps.PREFIXES[group])
    target = workspace / prefix
    target.mkdir(parents=True, mode=0o700, exist_ok=False)
    budget = [deps.MAX_BYTES]
    next_poll = monotonic()

    def poll():
        nonlocal next_poll
        now = monotonic()
        if now >= next_poll:
            authorize()
            next_poll = now + 0.5

    for name, spec in sorted(entries.items()):
        poll()
        parts = deps._parts(name)
        destination = target.joinpath(*parts)
        if spec == 'd':
            destination.mkdir(mode=0o700)
        else:
            with _open_directory(bundle, (*prefix.parts, *parts[:-1])) as directory:
                if spec.startswith('l:'):
                    link = os.readlink(parts[-1], dir_fd=directory)
                    deps._link(name, link, group)
                    if spec != 'l:' + link:
                        raise ValueError('Dependency link changed')
                    destination.symlink_to(link)
                else:
                    _copy_file(directory, parts[-1], destination, spec, budget, poll)
    # Verify the newly materialized bytes, types and exact membership before use.
    deps.verify_dependencies(workspace, group, entries, authorize=authorize)


def prepare_offline_job(job, *, source, bundle, jobs, guardian):
    """Return six independent workspaces in the worker's UUID job layout.

    The caller must coordinate exclusive preparation with worker launch. Never
    retry a partially created UUID: use a new administrator-approved session.
    """
    def authorize():
        guardian.require(ACTION)
        guardian.require(SNAPSHOT_ACTION)

    authorize()
    if (not isinstance(job, Job) or str(UUID(job.session)) != job.session
            or job.worker_uid == 0 or os.getresuid() != (job.worker_uid,) * 3):
        raise PermissionError('Expected approved job and independent worker identity')
    source, bundle, jobs = map(_directory, (source, bundle, jobs))
    paths = (source, bundle, jobs)
    if any(a == b or a in b.parents or b in a.parents for i, a in enumerate(paths) for b in paths[:i]):
        raise ValueError('Offline inputs and destination must be separate')
    info = jobs.stat()
    if info.st_uid != job.worker_uid or info.st_mode & 0o077:
        raise PermissionError('Private jobs directory required')
    catalogs = {group: dict(entries) for group, entries in job.dependencies}
    if set(catalogs) != set(deps.PREFIXES):
        raise ValueError('All approved dependency catalogs required')
    for group, entries in catalogs.items():
        deps.verify_dependencies(bundle, group, entries, authorize=authorize)
    authorize()
    root = jobs / job.session
    root.mkdir(mode=0o700)  # Existing UUID is never reused or overwritten.
    # Reserve the final UUID first; prepare under a separate private staging root.
    workspaces = prepare_source_workspaces(source, jobs, dict(job.manifest), guardian=guardian)
    for check in CHECKS:
        authorize()
        _copy_tree(bundle, workspaces[check.name], check.category, catalogs[check.category], authorize=authorize)
    authorize()
    staging = next(iter(workspaces.values())).parent
    # Atomic publication replaces only our own empty UUID reservation.
    # A nonempty destination is rejected by rename; callers must not race launch.
    staging.rename(root)
    return {check.name: root / check.name for check in CHECKS}
