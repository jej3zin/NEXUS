"""Bounded read-only result exchange between independently provisioned UIDs.

A trusted worker exports summaries, never logs or its database. Ownership is
not cryptographic attestation; a compromised worker can misreport results.
"""
import os
from pathlib import Path
import stat
import tempfile

from nexus.selfdev_startup_summary import LIMIT, MAX_BYTES, encode_reports, decode_reports

EXPORT = Path('/var/lib/nexus-validation-results')
NAME = 'recent.json'
ACTION = 'selfdev.startup.export'


def _directory(root, worker_uid):
    if type(worker_uid) is not int or not 0 < worker_uid < 2**32 - 1:
        raise ValueError('Expected worker UID')
    root = Path(root)
    if not root.is_absolute() or root == Path('/') or '..' in root.parts:
        raise ValueError('Expected absolute export directory')
    for parent in reversed(root.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise PermissionError('Unsafe export ancestor')
    info = root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != worker_uid
            or info.st_mode & 0o027 or not info.st_mode & stat.S_ISGID):
        raise PermissionError('Expected private setgid export directory')
    return root, info.st_gid


def publish_results(records, *, worker_uid, authorize, root=EXPORT):
    authorize()
    if os.getresuid() != (worker_uid,) * 3:
        raise PermissionError('Only the worker may publish')
    root, group = _directory(root, worker_uid)
    payload = encode_reports(records)
    fd, name = tempfile.mkstemp(prefix='.report-', dir=root)
    try:
        with os.fdopen(fd, 'wb') as stream:
            if os.fstat(stream.fileno()).st_gid != group:
                raise PermissionError('Unexpected export group')
            stream.write(payload)
            stream.flush()
            os.fchmod(stream.fileno(), 0o640)
            os.fsync(stream.fileno())
        authorize()
        os.replace(name, root / NAME)
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def read_results(*, worker_uid, root=EXPORT):
    root, group = _directory(root, worker_uid)
    fd = os.open(root / NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != worker_uid
                or info.st_gid != group or info.st_nlink != 1 or info.st_mode & 0o7137):
            raise PermissionError('Unsafe worker summary file')
        data = stream.read(MAX_BYTES + 1)
    return decode_reports(data)


def merge_results(inspection, worker):
    # Each stream is already bounded. A conflicting UUID is never silently
    # replaced with a more favorable result.
    rows = {}
    for row in [*inspection, *worker]:
        prior = rows.setdefault(row['session'], row)
        if prior != row:
            raise ValueError('Conflicting validation session')
    return sorted(rows.values(), key=lambda row: (row['ended'], row['session']), reverse=True)[:LIMIT]
