"""Internal evidence persistence; caller must establish trusted scanner provenance."""
from .library_scanner_contract import scan_event
from .library_quarantine_store import apply_event
from .library_quarantine_state import State

def initialize_evidence(db):
    if db.in_transaction or db.execute("PRAGMA user_version").fetchone()[0]!=1:
        raise RuntimeError("Expected initialized idle quarantine database")
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS quarantine_evidence(
            item_id TEXT NOT NULL, revision INTEGER NOT NULL,
            sha256 TEXT NOT NULL, size INTEGER NOT NULL,
            verdict TEXT NOT NULL, engine TEXT NOT NULL,
            engine_version TEXT NOT NULL, signatures_version TEXT NOT NULL,
            policy_id TEXT NOT NULL,
            PRIMARY KEY(item_id,revision)
        ) WITHOUT ROWID""")

def record_evidence(db,item,revision,evidence,*,policy_id):
    if not db.in_transaction:
        raise RuntimeError("Expected caller transaction")
    row=db.execute("SELECT sha256,size,state,revision FROM quarantine_items WHERE id=?",(item,)).fetchone()
    if row is None or row[2]!=State.SCANNING.value or row[3]!=revision:
        raise RuntimeError("Unknown or stale scan")
    event=scan_event(evidence,sha256=row[0],size=row[1],policy_id=policy_id)
    db.execute("SAVEPOINT scanner_evidence")
    try:
        state,new_revision=apply_event(db,item,revision,event)
        db.execute("INSERT INTO quarantine_evidence VALUES(?,?,?,?,?,?,?,?,?)",
            (item,new_revision,evidence.sha256,evidence.size,evidence.verdict.value,
             evidence.engine,evidence.engine_version,evidence.signatures_version,evidence.policy_id))
        db.execute("RELEASE scanner_evidence")
        return state,new_revision
    except BaseException:
        db.execute("ROLLBACK TO scanner_evidence")
        db.execute("RELEASE scanner_evidence")
        raise
