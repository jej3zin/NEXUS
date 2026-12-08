"""Stage reminders and notification history from a legacy SQLite snapshot."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from nexus.schema import check_schema, _normalized

# Optional, inert archive: does not change the Foundation schema version.
# Never consumed by the reminder scheduler.
ARCHIVE_SQL = """CREATE TABLE IF NOT EXISTS agenda_legacy_import (
    kind TEXT NOT NULL CHECK(kind IN ('scheduled_jobs', 'notifications')),
    legacy_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(kind, legacy_id)
)"""
MAX_RECORDS = 10000
MAX_PAYLOAD_BYTES = 16384


def check_archive(db):
    row = db.execute("SELECT type, sql FROM sqlite_schema WHERE name='agenda_legacy_import'").fetchone()
    if row is None:
        return False
    if row[0] != "table" or _normalized(row[1]) != _normalized(ARCHIVE_SQL):
        raise ValueError("Incompatible legacy archive")
    if db.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger' AND tbl_name='agenda_legacy_import'").fetchone():
        raise ValueError("Unexpected legacy archive trigger")
    return True


JOBS = (
    "id", "title", "description", "job_type", "recurrence", "next_run_at",
    "timezone_name", "enabled", "created_at", "last_run_at", "run_count",
)
JOB_DEFAULTS = {
    "priority": 3,
    "manual_order": 0,
    "project_id": None,
    "paused": 0,
    "desktop_notification": 1,
}
NOTIFICATIONS = ("id", "job_id", "title", "message", "created_at", "read_at", "severity")


def _read_rows(db, table, required, defaults):
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE name=? AND type='table' AND sql LIKE 'CREATE TABLE%'", (table,)).fetchone():
        raise ValueError(f"Unsupported legacy schema for {table}")
    columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
    if not set(required) <= columns:
        raise ValueError(f"Unsupported legacy schema for {table}")
    selected = (*required, *(field for field in defaults if field in columns))
    for index, row in enumerate(db.execute(f"SELECT {', '.join(selected)} FROM {table} LIMIT ?", (MAX_RECORDS+1,))):
        if index >= MAX_RECORDS:
            raise ValueError(f"Legacy record limit exceeded for {table}")
        values = defaults | dict(row)
        ident = values["id"]
        if not isinstance(ident, str) or not ident.strip() or len(ident) > 200:
            raise ValueError(f"Invalid identifier in {table}")
        payload = json.dumps(values, ensure_ascii=False, allow_nan=False)
        if len(payload.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise ValueError(f"Legacy payload too large for {table}")
        yield ident, payload


def import_agenda(source: Path, destination: Path) -> dict[str, int]:
    """Append each legacy ID once, leaving imported records inert."""
    source = source.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Legacy source must be a regular file")
    check_schema(destination)
    if source.samefile(destination):
        raise ValueError("Source and destination must be different databases")
    counts = {}
    with (
        closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as legacy,
        closing(sqlite3.connect(destination.absolute().as_uri() + "?mode=rw", uri=True)) as foundation,
        foundation,
    ):
        legacy.row_factory = sqlite3.Row
        legacy.execute("PRAGMA trusted_schema=OFF")
        legacy.execute("BEGIN")
        foundation.execute("BEGIN IMMEDIATE")
        foundation.execute("PRAGMA trusted_schema=OFF")
        if not check_archive(foundation):
            foundation.execute(ARCHIVE_SQL)
        for kind, required, defaults in (
            ("scheduled_jobs", JOBS, JOB_DEFAULTS),
            ("notifications", NOTIFICATIONS, {}),
        ):
            counts[kind] = 0
            for ident, payload in _read_rows(legacy, kind, required, defaults):
                existing = foundation.execute(
                    "SELECT payload FROM agenda_legacy_import WHERE kind=? AND legacy_id=?",
                    (kind, ident),
                ).fetchone()
                if existing is not None:
                    if json.loads(existing[0]) != json.loads(payload):
                        raise ValueError(f"Conflicting legacy identifier in {kind}")
                    continue
                if foundation.execute(
                    "SELECT count(*) FROM agenda_legacy_import WHERE kind=?", (kind,)
                ).fetchone()[0] >= MAX_RECORDS:
                    raise ValueError(f"Archive record limit exceeded for {kind}")
                foundation.execute(
                    "INSERT INTO agenda_legacy_import(kind, legacy_id, payload) VALUES (?,?,?)",
                    (kind, ident, payload),
                )
                counts[kind] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Legacy SQLite snapshot")
    parser.add_argument("destination", type=Path, help="Existing Foundation SQLite database")
    args = parser.parse_args()
    try:
        print(json.dumps(import_agenda(args.source, args.destination)))
    except (OSError, sqlite3.Error, TypeError, ValueError) as error:
        parser.exit(1, f"Agenda import failed: {error}\n")


if __name__ == "__main__":
    main()
