"""Internal Guardian-gated planning only; no upload authorization or launch."""
from time import time

from .guardian import Decision
from .library_catalog_guardian import _authorize
from .library_acquisition_guardian import _transaction, _check_db_directory
from .library_acquisition_handoff import _durable, _database_identity
from .library_quarantine_worker import worker_lease
from . import library_seeding_queue as queue
from .library_seeding_state import Event, State

PLAN = "library.seeding.plan"
REDISTRIBUTION = "library.seeding.redistribution.approve"
READ = "library.seeding.read"
CONTROL = "library.seeding.control"
RECOVER = "library.seeding.recover"


def _metadata_transaction(guardian, db, action, operation, *, cancelled, epoch=None):
    if epoch is None:
        epoch = _authorize(guardian, (action,))
    _durable(db)
    identity = _database_identity(db)

    def checked():
        if _database_identity(db) != identity:
            raise PermissionError("Seeding database identity changed")
        result = operation()
        if _database_identity(db) != identity:
            raise PermissionError("Seeding database identity changed")
        return result

    return _transaction(guardian, db, action, checked, cancelled=cancelled, epoch=epoch)


def guarded_enqueue(guardian, db, intent, *, approval, cancelled):
    """Require fresh exact-intent approval even on an idempotent retry.

    Trusted controller issues REDISTRIBUTION approval with intent.scope().
    The approval records intent to plan eligible redistribution only.
    It never proves legal entitlement, releases quarantine or grants upload,
    external network, or worker privileges. Never persist the token.
    """
    if type(intent) is not queue.Intent:
        raise ValueError("Expected seeding intent")
    intent.__post_init__()
    if type(approval) is not str or not approval or len(approval) > 256:
        raise PermissionError("Explicit redistribution approval required")

    def stopped():
        now = time()
        if not now < intent.expires_at <= now + queue.MAX_PLAN_AGE:
            raise PermissionError("Expired or excessive seeding plan lifetime")
        return cancelled()

    if stopped():
        raise InterruptedError("Seeding plan cancelled")
    with guardian.lock:
        epoch = _authorize(guardian, (PLAN,))
        # An unconditional allow is deliberately insufficient for this action.
        if guardian.policy.evaluate(REDISTRIBUTION) != Decision.APPROVAL_REQUIRED:
            raise PermissionError("Redistribution must require explicit approval")
        guardian.require(REDISTRIBUTION, scope=intent.scope(), approval=approval)
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise PermissionError("Seeding plan approval revoked")

    # Same bounded SQLite/Guardian publication machinery as acquisition,
    # with independent explicit PLAN permission; no network action.
    def publish():
        if guardian.policy.evaluate(REDISTRIBUTION) != Decision.APPROVAL_REQUIRED:
            raise PermissionError("Redistribution policy changed")
        return queue.enqueue(db, intent)

    return _metadata_transaction(guardian, db, PLAN, publish, cancelled=stopped, epoch=epoch)


def guarded_page(guardian, db, *, cancelled, after=0, limit=queue.MAX_PAGE, state=None):
    return _metadata_transaction(guardian, db, READ,
        lambda: queue.page(db, after=after, limit=limit, state=state), cancelled=cancelled)


def guarded_control(guardian, db, request_id, revision, event, *, cancelled):
    if not isinstance(event, Event) or event not in (Event.PAUSE, Event.BLOCK, Event.CANCEL):
        raise PermissionError("Seeding control event not allowed")

    def operation():
        queue._require_transaction(db)
        if queue._get(db, request_id).state not in (State.PROPOSED, State.PAUSED,
                                                    State.INTERRUPTED):
            raise PermissionError("Seeding worker ownership required")
        return queue.apply_event(db, request_id, revision, event)

    return _metadata_transaction(guardian, db, CONTROL, operation, cancelled=cancelled)


def guarded_recover(guardian, db, directory_fd, request_id, revision, *, cancelled):
    """Passive interruption with an exclusive cooperative DB-directory lease.

    Future workers must hold the same lease through teardown. This is not
    proof a noncooperating external process is absent; no worker exists in R2.
    """
    epoch = _authorize(guardian, (RECOVER,))
    if cancelled():
        raise InterruptedError("Seeding recovery cancelled")
    with worker_lease(directory_fd):
        _check_db_directory(db, directory_fd)
        return _metadata_transaction(guardian, db, RECOVER,
            lambda: queue.apply_event(db, request_id, revision, Event.INTERRUPT),
            cancelled=cancelled, epoch=epoch)
