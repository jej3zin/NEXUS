"""Internal Guardian workflow for trusted scanner adapters."""
from .library_catalog_guardian import _authorize,_cancelled
from .library_quarantine_guardian import SCAN
import os
from .library_scanner_input import verified_input, object_stamp
from .library_quarantine_worker import worker_lease
from .library_scanner_admission import admission
from .library_scanner_snapshot import sealed_snapshot
from .library_scanner_publication import publish_evidence
from .library_quarantine_state import Event
from .library_quarantine_store import apply_event

def run_scan(guardian,db,directory_fd,item,revision,*,scanner,policy_id,max_bytes,cancelled):
    epoch=_authorize(guardian,(SCAN,))
    with worker_lease(directory_fd) as owned:
        return _run_owned(guardian,db,owned,item,revision,scanner=scanner,
            policy_id=policy_id,max_bytes=max_bytes,cancelled=cancelled,epoch=epoch)


def _run_owned(guardian,db,directory_fd,item,revision,*,scanner,policy_id,max_bytes,cancelled,epoch,
               actions=(SCAN,),external_binding_check=None):
    if SCAN not in actions:
        raise PermissionError("Scanner permission required")
    def check_external():
        if external_binding_check is not None:
            external_binding_check()
    def stop():
        return _cancelled(guardian,epoch,cancelled)
    with guardian.authorized_publication(epoch,actions):
        if stop():
            raise InterruptedError("Scan cancelled")
        if db.in_transaction:
            raise RuntimeError("Expected idle connection")
        db.execute("BEGIN IMMEDIATE")
        try:
            check_external()
            # Bind the exact object mapping in the transaction that starts the scan.
            row=db.execute("""SELECT i.sha256,i.size,o.object_name
                FROM quarantine_items i JOIN quarantine_objects o ON i.id=o.item_id
                WHERE i.id=? AND i.revision=?""",(item,revision)).fetchone()
            if row is None:
                raise RuntimeError("Missing or stale object")
            digest,size,name=row
            _,active_revision=apply_event(db,item,revision,Event.START_SCAN)
            check_external()
            if stop():
                raise InterruptedError("Scan cancelled")
            db.commit()
        except BaseException:
            db.rollback()
            raise
    with verified_input(directory_fd,name,sha256=digest,size=size,max_bytes=max_bytes,cancelled=stop) as fd:
        stamp=object_stamp(os.fstat(fd))
        with sealed_snapshot(fd,sha256=digest,size=size,max_bytes=min(max_bytes,64*1024*1024),cancelled=stop) as snapshot:
            check_external()
            if stop():
                raise InterruptedError("Scan cancelled before launch")
            evidence=scanner(snapshot,sha256=digest,size=size,policy_id=policy_id,cancelled=stop)
    if stop():
        raise InterruptedError("Scan cancelled or revoked")
    # Confirm the *same* physical object and DB mapping after scanning and
    # again inside the publication transaction before and after the insert.
    with verified_input(directory_fd,name,sha256=digest,size=size,max_bytes=max_bytes,cancelled=stop) as fd:
        def check_binding():
            check_external()
            current=db.execute("""SELECT i.sha256,i.size,o.object_name
                FROM quarantine_items i JOIN quarantine_objects o ON i.id=o.item_id
                WHERE i.id=?""",(item,)).fetchone()
            if current is None or tuple(current)!=(digest,size,name):
                raise RuntimeError("Scan object mapping changed")
            if (object_stamp(os.fstat(fd))!=stamp or
                    object_stamp(os.stat(name,dir_fd=directory_fd,follow_symlinks=False))!=stamp):
                raise RuntimeError("Scan object changed or replaced")
        return publish_evidence(guardian,db,item,active_revision,evidence,
            epoch=epoch,policy_id=policy_id,cancelled=cancelled,binding_check=check_binding,actions=actions)


def recover_interrupted_scan(guardian,db,item,revision,*,directory_fd,cancelled):
    """Recover metadata only with exclusive worker and scanner admission.

    A retained scanner unit marker must be reconciled via R4.42 first.
    The trusted controller supplies the same private directory for this DB.
    """
    epoch=_authorize(guardian,(SCAN,))
    with worker_lease(directory_fd), admission():
        if db.in_transaction:
            raise RuntimeError("Expected idle connection")
        with guardian.authorized_publication(epoch,(SCAN,)):
            if _cancelled(guardian,epoch,cancelled):
                raise InterruptedError("Scan recovery cancelled")
            db.execute("BEGIN IMMEDIATE")
            try:
                # Require a staged object mapping, even when bytes are missing.
                if db.execute("SELECT 1 FROM quarantine_objects WHERE item_id=?",(item,)).fetchone() is None:
                    raise RuntimeError("Missing quarantine object mapping")
                result=apply_event(db,item,revision,Event.SCAN_ERROR)
                if _cancelled(guardian,epoch,cancelled):
                    raise InterruptedError("Scan recovery cancelled")
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise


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
