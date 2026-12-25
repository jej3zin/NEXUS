"""Internal quarantine metadata store. No file access or authorization."""
import re
from uuid import uuid4
from .library_quarantine_state import State, Event, transition

_DIGEST=re.compile(r"[0-9a-f]{64}",re.ASCII)

def initialize(db):
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    db.execute("BEGIN IMMEDIATE")
    try:
        version=db.execute("PRAGMA user_version").fetchone()[0]
        if version==0:
            if db.execute("SELECT 1 FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' LIMIT 1").fetchone():
                raise RuntimeError("Unexpected database objects")
            db.execute("""CREATE TABLE quarantine_items(
                id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, size INTEGER NOT NULL CHECK(size>=0),
                source_ref TEXT NOT NULL, state TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0)
            ) WITHOUT ROWID""")
            db.execute("""CREATE TABLE quarantine_history(
                item_id TEXT NOT NULL, revision INTEGER NOT NULL,
                previous_state TEXT NOT NULL, event TEXT NOT NULL, next_state TEXT NOT NULL,
                PRIMARY KEY(item_id,revision)
            ) WITHOUT ROWID""")
            db.execute("PRAGMA user_version=1")
        elif version!=1:
            raise RuntimeError("Unsupported quarantine schema")
        for table,columns in (
            ("quarantine_items",("id","sha256","size","source_ref","state","revision")),
            ("quarantine_history",("item_id","revision","previous_state","event","next_state")),
        ):
            if tuple(row[1] for row in db.execute("PRAGMA table_info("+table+")"))!=columns:
                raise RuntimeError("Invalid quarantine schema")
        db.commit()
    except BaseException:
        db.rollback()
        raise

def register(db,sha256,size,source_ref):
    """Register metadata only; caller must independently verify bytes."""
    if not db.in_transaction:
        raise RuntimeError("Expected caller transaction")
    if not isinstance(sha256,str) or not _DIGEST.fullmatch(sha256):
        raise ValueError("Invalid digest")
    if type(size) is not int or not 0<=size<=2**63-1:
        raise ValueError("Invalid size")
    if not isinstance(source_ref,str) or not 1<=len(source_ref)<=1024 or any(ord(c)<32 for c in source_ref):
        raise ValueError("Invalid opaque source reference")
    item=uuid4().hex
    db.execute("INSERT INTO quarantine_items VALUES(?,?,?,?,?,0)",
               (item,sha256,size,source_ref,State.PENDING.value))
    return item

def apply_event(db,item,expected_revision,event):
    """Compare-and-set state and append history in the same caller transaction."""
    if not db.in_transaction:
        raise RuntimeError("Expected caller transaction")
    if type(expected_revision) is not int or expected_revision<0:
        raise ValueError("Invalid revision")
    row=db.execute("SELECT state,revision FROM quarantine_items WHERE id=?",(item,)).fetchone()
    if row is None or row[1]!=expected_revision:
        raise RuntimeError("Unknown or stale quarantine record")
    previous=State(row[0])
    following=transition(previous,event)
    revision=expected_revision+1
    db.execute("SAVEPOINT quarantine_event")
    try:
        cursor=db.execute("UPDATE quarantine_items SET state=?,revision=? WHERE id=? AND revision=?",
                          (following.value,revision,item,expected_revision))
        if cursor.rowcount!=1:
            raise RuntimeError("Stale quarantine record")
        db.execute("INSERT INTO quarantine_history VALUES(?,?,?,?,?)",
                   (item,revision,previous.value,event.value,following.value))
        db.execute("RELEASE quarantine_event")
    except BaseException:
        db.execute("ROLLBACK TO quarantine_event")
        db.execute("RELEASE quarantine_event")
        raise
    return following,revision
