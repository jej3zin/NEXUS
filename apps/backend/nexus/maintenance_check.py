"""Read-only, time-bounded SQLite maintenance checks."""

from contextlib import closing
from pathlib import Path
from shutil import disk_usage
import sqlite3
from time import monotonic

from nexus.schema import SCHEMA_VERSION, check_current_objects, read_schema_version


def database_report(path: Path, *, snapshot: bool = False) -> dict[str, str | dict[str, int]]:
    deadline = monotonic() + 1
    status = "unavailable"
    schema = "not_checked"
    backup = None
    uri = path.as_uri() + ("?mode=ro&immutable=1" if snapshot else "?mode=ro")
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=0.5)) as database:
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
                    if not snapshot:
                        page_count = database.execute("PRAGMA page_count").fetchone()[0]
                        page_size = database.execute("PRAGMA page_size").fetchone()[0]
                        try:
                            free_bytes = disk_usage(path.parent).free
                        except OSError:
                            pass
                        else:
                            backup = {"estimated_bytes": page_count * page_size, "volume_free_bytes": free_bytes}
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
    report: dict[str, str | dict[str, int]] = {"status": status, "schema": schema}
    if backup is not None and schema == "ok":
        report["backup"] = backup
    return report
