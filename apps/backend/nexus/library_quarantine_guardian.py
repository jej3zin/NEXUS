"""Internal quarantine authorization gates; no default grants or endpoints."""
from .library_catalog_guardian import _authorize
from .library_quarantine_store import register, apply_event
from .library_quarantine_state import Event

STAGE="library.quarantine.stage"
SCAN="library.quarantine.scan"
REVIEW="library.quarantine.review"
RELEASE="library.quarantine.release"
INVALIDATE="library.quarantine.invalidate"

def _transaction(guardian,db,action,operation,*,cancelled):
    epoch=_authorize(guardian,(action,))
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    with guardian.authorized_publication(epoch,(action,)):
        if cancelled():
            raise InterruptedError("Quarantine operation cancelled")
        db.execute("BEGIN IMMEDIATE")
        try:
            result=operation()
            if cancelled():
                raise InterruptedError("Quarantine operation cancelled")
            db.commit()
            return result
        except BaseException:
            db.rollback()
            raise

def guarded_register(guardian,db,sha256,size,source_ref,*,cancelled):
    """Metadata only. Trusted internal caller must verify isolated bytes."""
    return _transaction(guardian,db,STAGE,
        lambda:register(db,sha256,size,source_ref),cancelled=cancelled)

def guarded_invalidate(guardian,db,item,revision,*,cancelled):
    return _transaction(guardian,db,INVALIDATE,
        lambda:apply_event(db,item,revision,Event.INVALIDATE),cancelled=cancelled)

def guarded_start_scan(guardian,db,item,revision,*,cancelled):
    return _transaction(guardian,db,SCAN,
        lambda:apply_event(db,item,revision,Event.START_SCAN),cancelled=cancelled)

# Scan verdict, review and release intentionally have no callable gate yet.
# They require verified scanner evidence and isolated storage integration.
