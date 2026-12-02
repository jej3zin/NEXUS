"""Prepare empty private journals as the dedicated maintenance identity.

Only run after an administrator provisions a stable private state directory.
Existing databases are never truncated, replaced or repaired here.
"""
import os
from pathlib import Path

from nexus.selfdev_boundary import (
    _check_uid, _check_directory, _check_file, check_maintenance_boundary,
)

DATABASES = ('guardian.db', 'review.db', 'startup.db')


def prepare_state(storage, *, maintenance_uid, application_uid):
    _check_uid(maintenance_uid)
    _check_uid(application_uid)
    if maintenance_uid == application_uid or os.getresuid() != (maintenance_uid,) * 3:
        raise PermissionError('Independent maintenance identity required')
    storage = Path(storage)
    if (not storage.is_absolute() or storage == Path('/') or '..' in storage.parts
            or storage.resolve(strict=True) != storage):
        raise ValueError('Canonical private state directory required')
    for parent in reversed(storage.parents):
        _check_directory(parent, maintenance_uid, private=False)
    _check_directory(storage, maintenance_uid, private=True)
    # Refuse unsafe existing files before creating anything.
    for name in DATABASES:
        for suffix in ('', '-wal', '-shm', '-journal'):
            try:
                _check_file(storage / (name + suffix), maintenance_uid)
            except FileNotFoundError:
                pass
    fd = os.open(storage, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in DATABASES:
            try:
                created = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                  0o600, dir_fd=fd)
            except FileExistsError:
                _check_file(storage / name, maintenance_uid)
            else:
                os.close(created)
        os.fsync(fd)
    finally:
        os.close(fd)
    check_maintenance_boundary(maintenance_uid=maintenance_uid, agent_uid=application_uid, storage=storage)
    _check_file(storage / 'startup.db', maintenance_uid)
