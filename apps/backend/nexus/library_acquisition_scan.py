"""Internal receipt-bound scanner qualification; no network, release or new grant."""
from dataclasses import asdict
import os

from . import library_acquisition_handoff as handoff
from . import library_acquisition_queue as queue
from . import library_acquisition_storage as storage
from .library_acquisition_guardian import READ, _check_db_directory
from .library_acquisition_state import State, Event
from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_guardian import SCAN
from .library_quarantine_worker import worker_lease
from .library_scanner_workflow import _run_owned

_ACTIONS = (READ, SCAN)


def guarded_scan_acquisition(guardian, db, db_directory_fd, quarantine_db, quarantine_fd,
                             receipt, scan_revision, *, scanner, policy_id, max_bytes,
                             cancelled):
    """Require a confirmed receipt and recheck its binding through publication.

    Cooperating workers hold both directory leases in handoff order. The receipt
    is not an authority by itself, and the scanner separately verifies the exact
    stored bytes. This is not a cross-database ACID transaction or protection
    against malicious same-UID modification.
    """
    if type(receipt) is not handoff.Receipt:
        raise ValueError("Expected acquisition receipt")
    queue._validate_id(receipt.request_id)
    queue._validate_id(receipt.item_id)
    if (type(receipt.sha256) is not str or not queue._DIGEST.fullmatch(receipt.sha256)
            or type(receipt.revision) is not int or not 1 <= receipt.revision <= queue.MAX_REVISION
            or type(scan_revision) is not int or not 0 <= scan_revision <= queue.MAX_REVISION
            or type(max_bytes) is not int or not 1 <= max_bytes <= 64*1024*1024
            or type(receipt.size) is not int or not 0 <= receipt.size <= max_bytes
            or type(policy_id) is not str or not 1 <= len(policy_id) <= 256
            or any(ord(c)<32 for c in policy_id)):
        raise ValueError("Invalid acquisition scan binding or budget")

    epoch = _authorize(guardian, _ACTIONS)

    def check():
        if _cancelled(guardian, epoch, cancelled):
            raise InterruptedError("Acquisition scan interrupted")

    check()
    with worker_lease(db_directory_fd) as owned, worker_lease(quarantine_fd) as destination:
        _check_db_directory(db, owned)
        handoff._durable(db)
        handoff._durable(quarantine_db)
        db_identity = handoff._database_identity(db)
        q_identity = handoff._database_identity(quarantine_db)
        if db_identity == q_identity:
            raise PermissionError("Separate quarantine database required")
        target = handoff._digest([q_identity,storage._identity(os.fstat(destination))])

        def metadata():
            check()
            _check_db_directory(db, owned)
            if (handoff._database_identity(db),handoff._database_identity(quarantine_db)) != (db_identity,q_identity):
                raise PermissionError("Acquisition scan databases changed")
            queue._check_schema(db)
            handoff._check_link_schema(quarantine_db)
            job = queue._get(db,receipt.request_id)
            if job.state is not State.QUARANTINED or job.revision != receipt.revision:
                raise PermissionError("Current confirmed acquisition required")
            history = db.execute("""SELECT revision,previous_state,event,next_state
                FROM main.acquisition_history WHERE request_id=? ORDER BY revision DESC LIMIT 1""",
                (receipt.request_id,)).fetchone()
            if history != (receipt.revision, State.VERIFYING.value,
                            Event.QUARANTINE_CONFIRMED.value, State.QUARANTINED.value):
                raise PermissionError("Missing acquisition confirmation history")
            cp = storage._read_checkpoint(db,receipt.request_id)
            if cp is None or (cp.sha256,cp.size) != (receipt.sha256,receipt.size) or cp.size > job.max_bytes:
                raise PermissionError("Acquisition checkpoint mismatch")
            binding = handoff._digest([receipt.request_id,job.protocol.value,job.source_digest,
                                      job.policy_digest,job.max_bytes,asdict(cp)])
            intent = db.execute("""SELECT binding,target,item_id FROM main.acquisition_handoffs
                WHERE request_id=?""",(receipt.request_id,)).fetchone()
            if intent != (binding,target,receipt.item_id):
                raise PermissionError("Confirmed handoff destination mismatch")
            linked = handoff._linked(quarantine_db,receipt.request_id,binding,cp.sha256,cp.size)
            if linked is None or linked[0] != receipt.item_id:
                raise PermissionError("Confirmed quarantine link mismatch")
            return job,cp,history,intent,linked

        initial = metadata()

        def binding_check():
            if metadata() != initial:
                raise RuntimeError("Acquisition scan binding changed")

        return _run_owned(guardian,quarantine_db,destination,receipt.item_id,scan_revision,
            scanner=scanner,policy_id=policy_id,max_bytes=max_bytes,cancelled=cancelled,
            epoch=epoch,actions=_ACTIONS,external_binding_check=binding_check)


def run_signature_acquisition_scan(guardian, db, db_directory_fd, quarantine_db, quarantine_fd,
                                   receipt, scan_revision, *, policy_id, max_bytes, cancelled):
    """Explicit qualification using the existing pinned-signature executor."""
    from .library_scanner_executor import execute_signature_candidate
    return guarded_scan_acquisition(guardian,db,db_directory_fd,quarantine_db,quarantine_fd,
        receipt,scan_revision,scanner=execute_signature_candidate,policy_id=policy_id,
        max_bytes=max_bytes,cancelled=cancelled)
