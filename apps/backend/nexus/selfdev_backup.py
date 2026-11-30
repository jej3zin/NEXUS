"""Human-operated SQLite backup inspection; never restores the live database."""
from contextlib import closing
from hashlib import sha256
from hmac import compare_digest
import sqlite3

ACTION = "selfdev.backup.inspect"
MAX_BYTES = 16 * 1024 * 1024


def _validate(db):
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA query_only=ON")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("Foreign key check failed")
    tables = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_schema WHERE type='table'"
    )}
    if not {"selfdev_proposals", "selfdev_events"} <= tables:
        raise ValueError("Not a maintenance ledger")
    return {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            for name in ("selfdev_proposals", "selfdev_events")}


def snapshot_ledger(guardian, source):
    """Copy a trusted maintenance connection into memory; return bytes and digest."""
    guardian.require(ACTION)
    if source.in_transaction:
        raise ValueError("Source must not have an active transaction")
    pages = source.execute("PRAGMA page_count").fetchone()[0]
    size = source.execute("PRAGMA page_size").fetchone()[0]
    if pages * size > MAX_BYTES:
        raise ValueError("Ledger exceeds snapshot limit")
    with closing(sqlite3.connect(":memory:")) as target:
        def progress(status, remaining, total):
            if total * size > MAX_BYTES:
                raise ValueError("Ledger exceeds snapshot limit")
            if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise RuntimeError("Ledger busy; retry manually")
            guardian.require(ACTION)
        source.backup(target, pages=64, progress=progress)
        counts = _validate(target)
        data = target.serialize()
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Invalid snapshot size")
    guardian.require(ACTION)
    return {"data": data, "sha256": sha256(data).hexdigest(), "counts": counts}


def inspect_snapshot(guardian, data, expected_digest):
    """Validate a trusted backup in a temporary in-memory database only."""
    guardian.require(ACTION)
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Invalid snapshot size")
    if not isinstance(expected_digest, str) or len(expected_digest) != 64:
        raise ValueError("Invalid expected digest")
    if not compare_digest(sha256(data).hexdigest(), expected_digest):
        raise ValueError("Snapshot digest mismatch")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        counts = _validate(db)
    guardian.require(ACTION)
    return {"sha256": expected_digest, "counts": counts, "live_database_changed": False}
