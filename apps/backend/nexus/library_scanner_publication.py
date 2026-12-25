"""Trusted internal publication primitive; not a scanner attestation."""
from .library_catalog_guardian import _cancelled
from .library_quarantine_guardian import SCAN
from .library_scanner_evidence_store import record_evidence

def publish_evidence(guardian,db,item,revision,evidence,*,epoch,policy_id,cancelled):
    """Epoch must originate from authorization before the scan began."""
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    with guardian.authorized_publication(epoch,(SCAN,)):
        if _cancelled(guardian,epoch,cancelled):
            raise InterruptedError("Scan publication cancelled")
        db.execute("BEGIN IMMEDIATE")
        try:
            result=record_evidence(db,item,revision,evidence,policy_id=policy_id)
            if _cancelled(guardian,epoch,cancelled):
                raise InterruptedError("Scan publication cancelled")
            db.commit()
            return result
        except BaseException:
            db.rollback()
            raise
