"""Internal workflow for a trusted scanner adapter; no executable runner supplied."""
from .library_catalog_guardian import _authorize,_cancelled
from .library_quarantine_guardian import SCAN,guarded_start_scan
from .library_scanner_input import verified_input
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
        _,active_revision=guarded_start_scan(guardian,db,item,revision,cancelled=stop)
    digest,size,name=row
    with verified_input(directory_fd,name,sha256=digest,size=size,max_bytes=max_bytes,cancelled=stop) as fd:
        evidence=scanner(fd,sha256=digest,size=size,policy_id=policy_id,cancelled=stop)
    # Reverify the stored object before accepting a result.
    with verified_input(directory_fd,name,sha256=digest,size=size,max_bytes=max_bytes,cancelled=stop):
        return publish_evidence(guardian,db,item,active_revision,evidence,
            epoch=epoch,policy_id=policy_id,cancelled=cancelled)

def recover_interrupted_scan(guardian,db,item,revision,*,cancelled):
    """Requires exclusive worker ownership and fresh SCAN permission."""
    from .library_quarantine_guardian import _transaction
    return _transaction(guardian,db,SCAN,
        lambda:apply_event(db,item,revision,Event.SCAN_ERROR),cancelled=cancelled)
