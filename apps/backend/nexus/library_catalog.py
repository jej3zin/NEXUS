"""Internal catalog storage primitives for a trusted application-state connection.

No source filesystem access, automatic deletion, or Guardian grants.
Caller owns connection lifecycle, location validation and authorization.
"""
import re
import sqlite3

SCHEMA_VERSION = 1


def initialize(db: sqlite3.Connection):
    """Initialize a dedicated empty database; reject unknown versions."""
    if db.in_transaction:
        raise RuntimeError("Expected idle catalog connection")
    with db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            if db.execute("SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").fetchone():
                raise ValueError("Expected empty dedicated catalog")
            db.execute("""CREATE TABLE catalog_locations (
                volume_uuid TEXT NOT NULL,
                relative_path BLOB NOT NULL,
                size INTEGER NOT NULL CHECK(size >= 0),
                mtime_ns INTEGER NOT NULL,
                ctime_ns INTEGER NOT NULL,
                inode INTEGER NOT NULL,
                sha256 TEXT,
                license TEXT NOT NULL DEFAULT 'unknown',
                PRIMARY KEY(volume_uuid, relative_path)
            ) WITHOUT ROWID""")
            db.execute("CREATE INDEX catalog_content ON catalog_locations(sha256, size)")
            db.execute("PRAGMA user_version=1")
        elif version != SCHEMA_VERSION:
            raise ValueError("Unsupported catalog schema")
        columns = tuple(row[1] for row in db.execute("PRAGMA table_info(catalog_locations)"))
        if columns != ("volume_uuid", "relative_path", "size", "mtime_ns", "ctime_ns", "inode", "sha256", "license"):
            raise ValueError("Invalid catalog schema")
        index = tuple(row[2] for row in db.execute("PRAGMA index_info(catalog_content)"))
        if index != ("sha256", "size"):
            raise ValueError("Invalid catalog index")


def record_observation(db, uuid, entry, *, sha256=None):
    """Stage an observation in the caller's transaction; never commit implicitly."""
    if not db.in_transaction:
        raise RuntimeError("Catalog transaction required")
    if not isinstance(uuid, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", uuid):
        raise ValueError("Invalid volume UUID")
    path = entry.path
    if (type(path) is not bytes or not path or b"\x00" in path
            or any(part in (b"", b".", b"..") for part in path.split(b"/"))):
        raise ValueError("Invalid relative path")
    if sha256 is not None and (not isinstance(sha256, str)
                               or not re.fullmatch(r"[0-9a-f]{64}", sha256)):
        raise ValueError("Invalid SHA-256")
    db.execute("""INSERT INTO catalog_locations
        (volume_uuid, relative_path, size, mtime_ns, ctime_ns, inode, sha256)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(volume_uuid, relative_path) DO UPDATE SET
        size=excluded.size, mtime_ns=excluded.mtime_ns,
        ctime_ns=excluded.ctime_ns, inode=excluded.inode,
        sha256=excluded.sha256,
        license=CASE WHEN excluded.sha256 IS NOT NULL
            AND catalog_locations.sha256=excluded.sha256
            AND catalog_locations.size=excluded.size
            THEN catalog_locations.license ELSE 'unknown' END""",
        (uuid, path, entry.size, entry.mtime_ns, entry.ctime_ns, entry.inode, sha256))


def duplicate_candidates(db, sha256, size, *, limit=100):
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("Invalid query limit")
    if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError("Invalid SHA-256")
    return db.execute("""SELECT volume_uuid, relative_path FROM catalog_locations
        WHERE sha256=? AND size=? ORDER BY volume_uuid, relative_path LIMIT ?""",
        (sha256, size, limit)).fetchall()
