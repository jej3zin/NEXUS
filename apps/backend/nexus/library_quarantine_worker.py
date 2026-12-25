"""Cooperative exclusive ownership of a trusted private quarantine directory.

Uses a freshly opened directory description, not a marker file or shared
caller descriptor. All cooperating workers must use the same trusted
directory for a given quarantine DB. No protection against same-UID bypass.
"""
import fcntl
import os
import stat
from contextlib import contextmanager


class WorkerBusy(RuntimeError):
    pass


@contextmanager
def worker_lease(directory_fd):
    root = os.fstat(directory_fd)
    if (not stat.S_ISDIR(root.st_mode) or root.st_uid != os.getuid()
            or root.st_mode & 0o077):
        raise PermissionError("Private quarantine directory required")
    fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                 dir_fd=directory_fd)
    try:
        current = os.fstat(fd)
        if ((current.st_dev, current.st_ino) != (root.st_dev, root.st_ino)
                or current.st_uid != os.getuid() or current.st_mode & 0o077):
            raise PermissionError("Quarantine directory identity changed")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise WorkerBusy("Quarantine worker already active") from exc
        yield fd
    finally:
        os.close(fd)
