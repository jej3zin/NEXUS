"""Stage reminders and notification history from a legacy SQLite snapshot."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from nexus.schema import check_schema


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
    columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
    if not set(required) <= columns:
        raise ValueError(f"Unsupported legacy schema for {table}")
    selected = (*required, *(field for field in defaults if field in columns))
    for row in db.execute(f"SELECT {', '.join(selected)} FROM {table}"):
        values = defaults | dict(row)
        ident = values["id"]
        if not isinstance(ident, str) or not ident.strip() or len(ident) > 200:
            raise ValueError(f"Invalid identifier in {table}")
        yield ident, json.dumps(values, ensure_ascii=False, allow_nan=False)


def import_agenda(source: Path, destination: Path) -> dict[str, int]:
    """Append each legacy ID once, leaving imported records inert."""
    source = source.resolve(strict=True)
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
        foundation.execute(
            """CREATE TABLE IF NOT EXISTS agenda_legacy_import (
                kind TEXT NOT NULL CHECK(kind IN ('scheduled_jobs', 'notifications')),
                legacy_id TEXT NOT NULL,
                payload TEXT NOT NULL,
                PRIMARY KEY(kind, legacy_id)
            )"""
        )
        for kind, required, defaults in (
            ("scheduled_jobs", JOBS, JOB_DEFAULTS),
            ("notifications", NOTIFICATIONS, {}),
        ):
            result = foundation.executemany(
                """INSERT INTO agenda_legacy_import(kind, legacy_id, payload)
                VALUES (?, ?, ?) ON CONFLICT(kind, legacy_id) DO NOTHING""",
                ((kind, ident, payload) for ident, payload in _read_rows(legacy, kind, required, defaults)),
            )
            counts[kind] = result.rowcount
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
