"""Fail closed on unknown database schemas; never migrate implicitly."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import stat

SCHEMA_VERSION = 1


def check_schema(path: Path) -> None:
    meta = path.lstat()
    if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid():
        raise ValueError("Unsafe Foundation database")
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("SELECT version FROM schema_version").fetchall() != [(SCHEMA_VERSION,)]:
            raise ValueError("Unsupported Foundation schema; restore a compatible snapshot")


def initialize_schema(path: Path) -> None:
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        check_schema(path)
        return
    os.close(fd)
    # A crash before commit leaves an invalid file, not an implicitly migrated DB.
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO schema_version VALUES (?)", (SCHEMA_VERSION,))
    check_schema(path)
