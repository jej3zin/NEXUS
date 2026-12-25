"""Internal durable scan progress; no deletion or missing-file inference."""
import re

def initialize_progress(db):
    if db.in_transaction:
        raise RuntimeError("Dedicated initialization transaction required")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unsupported catalog")
        db.execute("""CREATE TABLE IF NOT EXISTS catalog_scan_progress (
            volume_uuid TEXT PRIMARY KEY,
            generation INTEGER NOT NULL CHECK(generation > 0),
            status TEXT NOT NULL CHECK(status IN ('running','interrupted','disconnected','complete')),
            batches INTEGER NOT NULL DEFAULT 0 CHECK(batches >= 0)
        ) WITHOUT ROWID""")

def _require(db, uuid):
    if not db.in_transaction:
        raise RuntimeError("Catalog transaction required")
    if not isinstance(uuid, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", uuid):
        raise ValueError("Invalid UUID")

def start_scan(db, uuid):
    _require(db, uuid)
    db.execute("""INSERT INTO catalog_scan_progress(volume_uuid,generation,status)
        VALUES (?,1,'running') ON CONFLICT(volume_uuid) DO UPDATE SET
        generation=generation+1,status='running',batches=0""", (uuid,))
    return db.execute("SELECT generation FROM catalog_scan_progress WHERE volume_uuid=?", (uuid,)).fetchone()[0]

def checkpoint(db, uuid, generation, *, status="running"):
    _require(db, uuid)
    if type(generation) is not int or generation < 1:
        raise ValueError("Invalid generation")
    if status not in ("running","interrupted","disconnected","complete"):
        raise ValueError("Invalid status")
    cursor = db.execute("""UPDATE catalog_scan_progress SET status=?,
        batches=batches+CASE WHEN ?='running' THEN 1 ELSE 0 END
        WHERE volume_uuid=? AND generation=? AND status='running'""",
        (status,status,uuid,generation))
    if cursor.rowcount != 1:
        raise RuntimeError("Stale or closed scan generation")

def read_progress(db, uuid):
    return db.execute("""SELECT generation,status,batches
        FROM catalog_scan_progress WHERE volume_uuid=?""", (uuid,)).fetchone()
