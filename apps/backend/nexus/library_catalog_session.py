"""Trusted internal session for a private local application-state directory."""
from contextlib import contextmanager,closing
from pathlib import Path
import os
import sqlite3
import stat
from .library_catalog_lock import catalog_worker_lock
from .library_catalog_runtime import initialize_runtime

@contextmanager
def catalog_session(state_directory):
    """All runtime operations must remain inside this cooperative lock."""
    directory=Path(state_directory).absolute()
    with catalog_worker_lock(directory):
        path=directory/"catalog.db"
        for suffix in ("","-wal","-shm","-journal"):
            candidate=Path(str(path)+suffix)
            if os.path.lexists(candidate):
                info=candidate.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_nlink!=1 or info.st_mode & 0o077:
                    raise PermissionError("Unsafe catalog database path")
        if not os.path.lexists(path):
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
            os.close(fd)
        with closing(sqlite3.connect(path,timeout=5)) as db:
            initialize_runtime(db)
            try:
                yield db
            finally:
                if db.in_transaction:
                    db.rollback()
