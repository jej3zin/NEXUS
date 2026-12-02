"""Conservative free-space admission and polling, not a filesystem quota."""
import os
from pathlib import Path
from time import monotonic

MIN_FREE_BYTES = 1024**3
MIN_FREE_INODES = 4096
POLL_SECONDS = 1.0
MAX_PATHS = 16


def require_disk_space(paths):
    """Measure the writable filesystem at each trusted, existing directory."""
    if not isinstance(paths, tuple) or not 1 <= len(paths) <= MAX_PATHS:
        raise ValueError('Bounded disk paths required')
    for path in paths:
        path = Path(path)
        try:
            if not path.is_absolute() or path.resolve(strict=True) != path:
                raise PermissionError('Canonical disk path required')
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                info = os.fstatvfs(fd)
            finally:
                os.close(fd)
            if (info.f_flag & os.ST_RDONLY or info.f_frsize <= 0
                    or info.f_bavail * info.f_frsize < MIN_FREE_BYTES
                    or info.f_files <= 0 or info.f_favail < MIN_FREE_INODES):
                raise PermissionError('Insufficient or unknown validation disk capacity')
        except (OSError, ValueError, RuntimeError) as exc:
            raise PermissionError('Validation disk capacity unavailable or unsafe') from exc


class DiskGuard:
    """One worker invocation; latch denial until a newly authorized invocation."""
    def __init__(self, paths):
        self.paths = tuple(paths)
        self.revoked = False
        self.next_check = 0.0
        self.require()

    def require(self):
        if self.revoked:
            raise PermissionError('Validation disk admission revoked')
        try:
            require_disk_space(self.paths)
        except (OSError, ValueError):
            self.revoked = True
            raise
        self.next_check = monotonic() + POLL_SECONDS

    def cancelled(self):
        if self.revoked:
            return True
        if monotonic() >= self.next_check:
            try:
                self.require()
            except (OSError, ValueError):
                return True
        return False
