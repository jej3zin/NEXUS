"""Coordinate crash recovery and project execution across local backend processes."""
from contextlib import contextmanager
import errno
import os
import stat


@contextmanager
def project_activity(path):
    path = path.resolve()
    with activity_lock(path.with_name(path.name + ".project-activity")) as acquired:
        yield acquired


@contextmanager
def activity_lock(lock_path, *, temporary=False):
    """Nonblocking kernel lock. Temporary task locks are opened under SQLite's writer lock."""
    owner = os.getpid()
    acquired = False
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(lock_path, flags, 0o600)
    try:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            raise PermissionError("Unsafe project activity lock")
        if os.name == "nt":
            import msvcrt
            def acquire():
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            if meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                raise PermissionError("Unsafe project activity lock")
            def acquire():
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            acquire()
        except OSError as error:
            if error.errno not in {errno.EACCES, errno.EAGAIN}:
                raise
            acquired = False
        else:
            acquired = True
        if temporary and acquired and (meta.st_size or not os.path.samestat(meta, lock_path.lstat())):
            acquired = False
            raise PermissionError("Invalid task activity file")
        yield acquired
    finally:
        # The kernel releases the lease on close, including process termination.
        try:
            if temporary and acquired and owner == os.getpid() and os.name != "nt":
                # Remove only our own empty sidecar, while still holding its lock.
                try:
                    if not os.fstat(fd).st_size and os.path.samestat(meta, lock_path.lstat()):
                        lock_path.unlink()
                except FileNotFoundError:
                    pass
        finally:
            os.close(fd)
