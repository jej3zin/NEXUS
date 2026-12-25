"""Internal cursor storage; mutations require a caller-owned transaction."""
from .library_directory_cursor import DirectoryCursor
from .library_directory_queue import _path
from .library_catalog_queue import _active

def initialize_cursors(db):
    if db.in_transaction or db.execute("PRAGMA user_version").fetchone()[0]!=1:
        raise ValueError("Expected idle catalog schema 1")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS catalog_directory_cursors (
            volume_uuid TEXT NOT NULL,generation INTEGER NOT NULL,relative_path BLOB NOT NULL,
            device INTEGER NOT NULL,inode INTEGER NOT NULL,mtime_ns INTEGER NOT NULL,
            ctime_ns INTEGER NOT NULL,mount_id INTEGER NOT NULL,after_name BLOB,
            PRIMARY KEY(volume_uuid,generation,relative_path)
        ) WITHOUT ROWID""")

def _pending(db,uuid,generation,path):
    _active(db,uuid,generation)
    _path(path)
    if db.execute("SELECT 1 FROM catalog_directories WHERE volume_uuid=? AND generation=? AND relative_path=?",(uuid,generation,path)).fetchone() is None:
        raise RuntimeError("Directory not pending")

def read_cursor(db,uuid,generation,path):
    _pending(db,uuid,generation,path)
    row=db.execute("""SELECT device,inode,mtime_ns,ctime_ns,mount_id,after_name
        FROM catalog_directory_cursors WHERE volume_uuid=? AND generation=? AND relative_path=?""",
        (uuid,generation,path)).fetchone()
    return None if row is None else DirectoryCursor(tuple(row[:5]),row[5])

def save_cursor(db,uuid,generation,path,expected,cursor):
    if not db.in_transaction:
        raise RuntimeError("Transaction required")
    if read_cursor(db,uuid,generation,path)!=expected:
        raise RuntimeError("Cursor changed")
    if cursor is None:
        db.execute("DELETE FROM catalog_directory_cursors WHERE volume_uuid=? AND generation=? AND relative_path=?",(uuid,generation,path))
        return
    if not isinstance(cursor,DirectoryCursor) or len(cursor.identity)!=5 or any(type(v) is not int for v in cursor.identity):
        raise ValueError("Invalid cursor identity")
    name=cursor.after
    if not isinstance(name,bytes) or name in (b"",b".",b"..") or b"/" in name or b"\x00" in name:
        raise ValueError("Invalid cursor name")
    if expected is not None and (expected.identity!=cursor.identity or (expected.after is not None and name<=expected.after)):
        raise ValueError("Non-monotonic cursor")
    db.execute("""INSERT INTO catalog_directory_cursors VALUES(?,?,?,?,?,?,?,?,?)
        ON CONFLICT(volume_uuid,generation,relative_path) DO UPDATE SET
        device=excluded.device,inode=excluded.inode,mtime_ns=excluded.mtime_ns,
        ctime_ns=excluded.ctime_ns,mount_id=excluded.mount_id,after_name=excluded.after_name""",
        (uuid,generation,path,*cursor.identity,name))
