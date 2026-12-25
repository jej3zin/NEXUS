"""Per-user admission and crash marker for the qualification scanner.

Only cooperating NEXUS processes are covered. Never replace the lock inode.
A retained marker requires explicit operator reconciliation; do not auto-clear.
"""
import fcntl
import os
import re
import stat
from contextlib import contextmanager

_NAME = "nexus-scanner-qualification.lock"
_UNIT = re.compile(r"nexus-scan-[0-9a-f]{32}\.service")


def validate_unit(unit):
    if not isinstance(unit, str) or not _UNIT.fullmatch(unit):
        raise ValueError("Invalid scanner unit")
    return unit


class AdmissionUnavailable(RuntimeError):
    pass


class Admission:
    def __init__(self, fd):
        self.fd = fd

    def begin(self, unit):
        validate_unit(unit)
        if os.fstat(self.fd).st_size:
            raise AdmissionUnavailable("Unreconciled scanner unit")
        data = (unit + "\n").encode("ascii")
        if os.pwrite(self.fd, data, 0) != len(data):
            raise OSError("Incomplete scanner marker")
        os.fsync(self.fd)

    def complete(self):
        os.ftruncate(self.fd, 0)
        os.fsync(self.fd)


@contextmanager
def _locked(runtime, *, create):
    runtime = runtime if runtime is not None else f"/run/user/{os.getuid()}"
    directory = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    fd = None
    try:
        root = os.fstat(directory)
        if root.st_uid != os.getuid() or root.st_mode & 0o077:
            raise PermissionError("Private runtime directory required")
        fd = os.open(_NAME, os.O_RDWR | (os.O_CREAT if create else 0) | os.O_NOFOLLOW |
                     os.O_NONBLOCK | os.O_CLOEXEC, 0o600, dir_fd=directory)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise PermissionError("Invalid scanner admission file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise AdmissionUnavailable("Scanner already admitted") from exc
        current = os.stat(_NAME, dir_fd=directory, follow_symlinks=False)
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise PermissionError("Scanner admission identity changed")
        yield directory, fd
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


@contextmanager
def admission(runtime=None):
    with _locked(runtime, create=True) as (_, fd):
        if os.fstat(fd).st_size:
            raise AdmissionUnavailable("Unreconciled scanner unit")
        yield Admission(fd)


@contextmanager
def _recovery_lease(expected_unit, runtime=None):
    """Never create, overwrite or unlink a marker to recover it."""
    data = (validate_unit(expected_unit) + "\n").encode("ascii")
    with _locked(runtime, create=False) as (directory, fd):
        def check_marker():
            info = os.fstat(fd)
            current = os.stat(_NAME, dir_fd=directory, follow_symlinks=False)
            if ((current.st_dev, current.st_ino) != (info.st_dev, info.st_ino)
                    or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or info.st_mode & 0o077
                    or info.st_size != len(data)
                    or os.pread(fd, len(data) + 1, 0) != data):
                raise AdmissionUnavailable("Recovery marker no longer matches exactly")

        check_marker()

        def clear():
            check_marker()
            try:
                Admission(fd).complete()
            except OSError:
                # Preserve the marker if truncation succeeded but syncing
                # failed. A storage failure during restoration is surfaced.
                if os.fstat(fd).st_size == 0:
                    if os.pwrite(fd, data, 0) != len(data):
                        raise OSError("Recovery marker restoration incomplete")
                    os.fsync(fd)
                raise

        yield clear
