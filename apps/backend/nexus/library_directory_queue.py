"""Internal directory frontier; no filesystem access or completeness inference."""
from .library_catalog_queue import _active

def initialize_frontier(db):
    if db.in_transaction or db.execute("PRAGMA user_version").fetchone()[0]!=1:
        raise ValueError("Expected idle catalog schema 1")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS catalog_directories (
            volume_uuid TEXT NOT NULL,generation INTEGER NOT NULL,
            relative_path BLOB NOT NULL,
            PRIMARY KEY(volume_uuid,generation,relative_path)
        ) WITHOUT ROWID""")

def _path(path):
    if not isinstance(path,bytes) or b"\x00" in path:
        raise ValueError("Invalid directory path")
    if path and (len(path.split(b"/"))>32 or any(p in (b"",b".",b"..") for p in path.split(b"/"))):
        raise ValueError("Invalid directory path")
    return path

def seed_frontier(db,uuid,generation):
    if not db.in_transaction:
        raise RuntimeError("Transaction required")
    _active(db,uuid,generation)
    db.execute("INSERT INTO catalog_directories VALUES(?,?,?)",(uuid,generation,b""))

def next_directory(db,uuid,generation):
    _active(db,uuid,generation)
    row=db.execute("""SELECT relative_path FROM catalog_directories
        WHERE volume_uuid=? AND generation=? ORDER BY relative_path LIMIT 1""",
        (uuid,generation)).fetchone()
    return None if row is None else row[0]

def advance_directory(db,uuid,generation,parent,children):
    """Caller must stage verified inventory entries in the same transaction."""
    if not db.in_transaction:
        raise RuntimeError("Transaction required")
    _active(db,uuid,generation)
    _path(parent)
    if type(children) not in (list,tuple) or len(children)>10000:
        raise ValueError("Invalid directory batch")
    prefix=parent+b"/" if parent else b""
    rows=[]
    for child in children:
        _path(child)
        if not child.startswith(prefix) or not child[len(prefix):] or b"/" in child[len(prefix):]:
            raise ValueError("Expected direct child")
        rows.append((uuid,generation,child))
    cursor=db.execute("DELETE FROM catalog_directories WHERE volume_uuid=? AND generation=? AND relative_path=?",
        (uuid,generation,parent))
    if cursor.rowcount!=1:
        raise RuntimeError("Directory not pending")
    db.executemany("INSERT OR IGNORE INTO catalog_directories VALUES(?,?,?)",rows)
