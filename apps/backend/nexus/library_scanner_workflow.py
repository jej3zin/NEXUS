"""Internal Guardian workflow for trusted scanner adapters."""
from .library_catalog_guardian import _authorize,_cancelled
from .library_quarantine_guardian import SCAN
from .library_scanner_input import verified_input
from .library_scanner_snapshot import sealed_snapshot
from .library_scanner_publication import publish_evidence
from .library_quarantine_state import Event
from .library_quarantine_store import apply_event

def run_scan(guardian,db,directory_fd,item,revision,*,scanner,policy_id,max_bytes,cancelled):
    epoch=_authorize(guardian,(SCAN,))
    def stop():
        return _cancelled(guardian,epoch,cancelled)
    with guardian.authorized_publication(epoch,(SCAN,)):
        if stop():
            raise InterruptedError("Scan cancelled")
        row=db.execute("""SELECT i.sha256,i.size,o.object_name
            FROM quarantine_items i JOIN quarantine_objects o ON i.id=o.item_id
            WHERE i.id=? AND i.revision=?""",(item,revision)).fetchone()
        if row is None:
            raise RuntimeError("Missing or stale object")
        if db.in_transaction:
            raise RuntimeError("Expected idle connection")
        db.execute("BEGIN IMMEDIATE")
        try:
            _,active_revision=apply_event(db,item,revision,Event.START_SCAN)
            if stop():
                raise InterruptedError("Scan cancelled")
            db.commit()
        except BaseException:
            db.rollback()
            raise
    digest,size,name=row
    with verified_input(directory_fd,name,sha256=digest,size=size,max_bytes=max_bytes,cancelled=stop) as fd:
        with sealed_snapshot(fd,sha256=digest,size=size,max_bytes=min(max_bytes,64*1024*1024),cancelled=stop) as snapshot:
            evidence=scanner(snapshot,sha256=digest,size=size,policy_id=policy_id,cancelled=stop)
    if stop():
        raise InterruptedError("Scan cancelled or revoked")
    # Reverify the stored object before accepting a result.
    with verified_input(directory_fd,name,sha256=digest,size=size,max_bytes=max_bytes,cancelled=stop):
        return publish_evidence(guardian,db,item,active_revision,evidence,
            epoch=epoch,policy_id=policy_id,cancelled=cancelled)

def recover_interrupted_scan(guardian,db,item,revision,*,cancelled):
    """Requires exclusive worker ownership and fresh SCAN permission."""
    from .library_quarantine_guardian import _transaction
    return _transaction(guardian,db,SCAN,
        lambda:apply_event(db,item,revision,Event.SCAN_ERROR),cancelled=cancelled)


def run_candidate_scan(guardian, db, directory_fd, item, revision, *, policy_id,
                       max_bytes, cancelled):
    """Internal qualification path only; no public routing or release grants."""
    from .library_scanner_executor import execute_candidate
    return run_scan(guardian, db, directory_fd, item, revision,
                    scanner=execute_candidate, policy_id=policy_id,
                    max_bytes=max_bytes, cancelled=cancelled)


def run_signature_candidate_scan(guardian, db, directory_fd, item, revision, *,
                                 policy_id, max_bytes, cancelled):
    """Explicit internal qualification with pinned signature evidence."""
    from .library_scanner_executor import execute_signature_candidate
    return run_scan(guardian, db, directory_fd, item, revision,
                    scanner=execute_signature_candidate, policy_id=policy_id,
                    max_bytes=max_bytes, cancelled=cancelled)
