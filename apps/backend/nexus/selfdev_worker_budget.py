"""Fail-closed preflight for an independently provisioned Linux worker cgroup.

Checks point-in-time kernel limits, not complete containment or disk quotas.
Never creates a cgroup, modifies limits, or moves a process.
"""
import os
from pathlib import Path
import stat

MEMBERSHIP = Path('/proc/self/cgroup')
CGROUP_ROOT = Path('/sys/fs/cgroup')
SERVICE = '/system.slice/nexus-validation-worker.service'
MAX_MEMORY = 4 * 1024**3
MAX_TASKS = 128
MAX_CPU_CORES = 2


def _protected(path, directory=False):
    info = path.lstat()
    if (not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            or info.st_uid != 0 or info.st_mode & 0o022 or os.access(path, os.W_OK)):
        raise PermissionError('Worker cgroup must not be writable by the service')


def _read(path):
    _protected(path)
    with path.open('rb') as handle:
        raw = handle.read(257)
    if len(raw) > 256:
        raise ValueError('Oversized cgroup control')
    return raw.decode('ascii').strip()


def _membership():
    with MEMBERSHIP.open('rb') as handle:
        raw = handle.read(4097)
    if len(raw) > 4096 or raw.decode('ascii').splitlines() != ['0::' + SERVICE]:
        raise PermissionError('Dedicated cgroup v2 worker service required')


def _positive(value, ceiling):
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) <= ceiling:
        raise ValueError('Missing or excessive worker limit')


def require_worker_budget():
    """Require finite aggregate CPU, memory, swap and task limits for this service."""
    if os.getuid() == 0 or os.getresuid() != (os.getuid(),) * 3:
        raise PermissionError('Non-root worker identity required')
    try:
        _membership()
        path = CGROUP_ROOT / SERVICE.lstrip('/')
        for directory in reversed((path, *path.parents)):
            _protected(directory, directory=True)
        for name in ('cgroup.procs', 'cgroup.threads', 'cgroup.subtree_control'):
            _protected(path / name)
        _positive(_read(path / 'memory.max'), MAX_MEMORY)
        if _read(path / 'memory.swap.max') != '0':
            raise ValueError('Worker swap must be disabled')
        _positive(_read(path / 'pids.max'), MAX_TASKS)
        quota, period = _read(path / 'cpu.max').split()
        _positive(period, 1_000_000)
        _positive(quota, MAX_CPU_CORES * int(period))
        _membership()
    except (OSError, ValueError) as exc:
        raise PermissionError('Worker aggregate limits unavailable or unsafe') from exc
