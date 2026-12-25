"""Cooperative process exclusion for a trusted application-state directory."""
from contextlib import contextmanager
import fcntl
import os
import stat

@contextmanager
def catalog_worker_lock(state_directory):
    """All cooperating workers must use the same directory and retain lock file.

    The directory must be private, trusted and on a filesystem supporting flock.
    Never unlink the lock file while any worker may be active.
    """
    directory=os.open(state_directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        info=os.fstat(directory)
        if info.st_uid!=os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("Catalog state directory must be private")
        fd=os.open(".catalog-worker.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,0o600,dir_fd=directory)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_nlink!=1 or info.st_mode & 0o077:
                raise PermissionError("Unsafe catalog lock")
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Catalog worker already active") from exc
            try:
                current=os.stat(".catalog-worker.lock",dir_fd=directory,follow_symlinks=False)
                if (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino):
                    raise RuntimeError("Catalog lock replaced")
                yield
            finally:
                fcntl.flock(fd,fcntl.LOCK_UN)
        finally:
            os.close(fd)
    finally:
        os.close(directory)
