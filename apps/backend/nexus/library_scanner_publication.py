"""Trusted internal publication primitive; not a scanner attestation."""
from .library_catalog_guardian import _cancelled
from .library_quarantine_guardian import SCAN
from .library_scanner_evidence_store import record_evidence

def publish_evidence(guardian,db,item,revision,evidence,*,epoch,policy_id,cancelled,binding_check=None,actions=(SCAN,)):
    """Epoch must originate from authorization before the scan began.

    The trusted file workflow supplies binding_check inside the transaction.
    Metadata-only callers do not attest a scanner or physical file.
    """
    if SCAN not in actions:
        raise PermissionError("Scanner permission required")
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    with guardian.authorized_publication(epoch,actions):
        if _cancelled(guardian,epoch,cancelled):
            raise InterruptedError("Scan publication cancelled")
        db.execute("BEGIN IMMEDIATE")
        try:
            if binding_check is not None:
                binding_check()
            result=record_evidence(db,item,revision,evidence,policy_id=policy_id)
            if binding_check is not None:
                binding_check()
            if _cancelled(guardian,epoch,cancelled):
                raise InterruptedError("Scan publication cancelled")
            db.commit()
            return result
        except BaseException:
            db.rollback()
            raise
