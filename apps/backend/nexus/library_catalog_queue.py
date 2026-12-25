"""Internal durable work queue; caller must enforce Guardian authorization."""
import re
from .library_inventory import InventoryEntry

def initialize_queue(db):
    if db.in_transaction or db.execute("PRAGMA user_version").fetchone()[0] != 1:
        raise ValueError("Expected idle catalog schema 1")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS catalog_pending (
            volume_uuid TEXT NOT NULL, generation INTEGER NOT NULL,
            relative_path BLOB NOT NULL, size INTEGER NOT NULL CHECK(size>=0),
            mtime_ns INTEGER NOT NULL, inode INTEGER NOT NULL, ctime_ns INTEGER NOT NULL,
            PRIMARY KEY(volume_uuid,generation,relative_path)
        ) WITHOUT ROWID""")

def _active(db, uuid, generation):
    if not isinstance(uuid,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}",uuid):
        raise ValueError("Invalid volume")
    if type(generation) is not int or generation < 1:
        raise ValueError("Invalid generation")
    if db.execute("SELECT 1 FROM catalog_scan_progress WHERE volume_uuid=? AND generation=? AND status='running'",(uuid,generation)).fetchone() is None:
        raise RuntimeError("Inactive generation")

def stage_entries(db, uuid, generation, entries):
    if not db.in_transaction:
        raise RuntimeError("Transaction required")
    _active(db,uuid,generation)
    if type(entries) not in (list,tuple) or not 1 <= len(entries) <= 256:
        raise ValueError("Invalid batch")
    rows=[]
    for e in entries:
        if not isinstance(e,InventoryEntry) or not isinstance(e.path,bytes) or b"\x00" in e.path or any(p in (b"",b".",b"..") for p in e.path.split(b"/")) or e.size<0:
            raise ValueError("Invalid entry")
        rows.append((uuid,generation,e.path,e.size,e.mtime_ns,e.inode,e.ctime_ns))
    db.executemany("""INSERT INTO catalog_pending VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(volume_uuid,generation,relative_path) DO UPDATE SET
        size=excluded.size,mtime_ns=excluded.mtime_ns,inode=excluded.inode,ctime_ns=excluded.ctime_ns""",rows)

def pending_entries(db, uuid, generation, *, limit=256):
    _active(db,uuid,generation)
    if type(limit) is not int or not 1 <= limit <= 256:
        raise ValueError("Invalid limit")
    return tuple(InventoryEntry(*row) for row in db.execute(
        """SELECT relative_path,size,mtime_ns,inode,ctime_ns FROM catalog_pending
        WHERE volume_uuid=? AND generation=? ORDER BY relative_path LIMIT ?""",(uuid,generation,limit)))
