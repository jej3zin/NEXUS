"""Read-only, time-bounded SQLite maintenance checks."""

from contextlib import closing
from pathlib import Path
import sqlite3
from time import monotonic

from nexus.schema import SCHEMA_VERSION, check_current_objects, read_schema_version


def database_report(path: Path) -> dict[str, str]:
    deadline = monotonic() + 1
    status = "unavailable"
    schema = "not_checked"
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)) as database:
            database.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            database.execute("BEGIN")
            rows = database.execute("PRAGMA quick_check(1)").fetchall()
            status = "ok" if rows == [("ok",)] else "needs_review"
            if status == "ok" and monotonic() < deadline:
                try:
                    check_current_objects(database)
                    if read_schema_version(database) != SCHEMA_VERSION:
                        raise ValueError("Unexpected Foundation schema version")
                except ValueError:
                    schema = "needs_review"
                else:
                    schema = "ok"
    except sqlite3.Error as error:
        code = getattr(error, "sqlite_errorcode", 0) & 0xff
        if status == "ok":
            schema = "needs_review" if code in (sqlite3.SQLITE_ERROR, sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB) else "unavailable"
        elif code in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            status = "needs_review"

    if monotonic() >= deadline:
        if status == "ok":
            schema = "timeout"
        else:
            status = "timeout"
    return {"status": status, "schema": schema}
