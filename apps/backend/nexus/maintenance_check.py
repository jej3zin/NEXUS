"""Read-only, time-bounded SQLite maintenance checks."""

from contextlib import closing
import sqlite3
from time import monotonic


def quick_check(path) -> str:
    deadline = monotonic() + 1
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)) as database:
            database.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            rows = database.execute("PRAGMA quick_check(1)").fetchall()
            if monotonic() >= deadline:
                return "timeout"
            return "ok" if rows == [("ok",)] else "needs_review"
    except sqlite3.Error as error:
        if getattr(error, "sqlite_errorcode", None) in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            return "needs_review"
        return "timeout" if monotonic() >= deadline else "unavailable"
