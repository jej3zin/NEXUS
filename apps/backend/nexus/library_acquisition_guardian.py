"""Guardian gates for acquisition metadata only; no launch or release gate."""
import os

from .library_catalog_guardian import _authorize
from .library_quarantine_worker import worker_lease
from . import library_acquisition_queue as queue
from .library_acquisition_state import Event, State

ENQUEUE = "library.acquisition.enqueue"
READ = "library.acquisition.read"
CONTROL = "library.acquisition.control"
RECOVER = "library.acquisition.recover"


def _transaction(guardian, db, action, operation, *, cancelled, epoch=None):
    actions = action if isinstance(action, tuple) else (action,)
    if epoch is None:
        epoch = _authorize(guardian, actions)
    if db.in_transaction:
        raise RuntimeError("Expected idle acquisition connection")
    if cancelled():
        raise InterruptedError("Acquisition operation cancelled")
    # Wait for SQLite outside the Guardian publication lease. Trusted callers
    # configure a short busy timeout. No arbitrary callback or I/O in the lease
    # except the cancellation predicate and bounded local metadata operations.
    if db.execute("PRAGMA busy_timeout").fetchone()[0] > 250:
        raise ValueError("Acquisition busy timeout must be at most 250 ms")
    db.execute("BEGIN IMMEDIATE")
    try:
        with guardian.authorized_publication(epoch, actions):
            if cancelled():
                raise InterruptedError("Acquisition operation cancelled")
            result = operation()
            if cancelled():
                raise InterruptedError("Acquisition operation cancelled")
            db.commit()
            return result
    except BaseException:
        db.rollback()
        raise


def guarded_enqueue(guardian, db, request_id, protocol, source_digest, policy_digest,
                    max_bytes, *, cancelled):
    return _transaction(guardian, db, ENQUEUE,
        lambda: queue.enqueue(db, request_id, protocol, source_digest, policy_digest, max_bytes),
        cancelled=cancelled)


def guarded_page(guardian, db, *, cancelled, after=0, limit=queue.MAX_PAGE, state=None):
    return _transaction(guardian, db, READ,
        lambda: queue.page(db, after=after, limit=limit, state=state), cancelled=cancelled)


def guarded_control(guardian, db, request_id, revision, event, *, cancelled):
    """Only inactive metadata can be controlled; active jobs need worker ownership."""
    if event not in (Event.PAUSE, Event.REQUEUE, Event.CANCEL) or not isinstance(event, Event):
        raise PermissionError("Acquisition control event not allowed")

    def operation():
        queue._require_transaction(db)
        if queue._get(db, request_id).state not in (State.QUEUED, State.PAUSED,
                                                     State.INTERRUPTED):
            raise PermissionError("Acquisition worker ownership required")
        return queue.apply_event(db, request_id, revision, event)

    return _transaction(guardian, db, CONTROL, operation, cancelled=cancelled)


def _check_db_directory(db, directory_fd):
    """Trusted controller binds a dedicated file DB to its private worker directory."""
    filename = next((row[2] for row in db.execute("PRAGMA database_list")
                     if row[1] == "main"), "")
    if not filename or not os.path.isabs(filename):
        raise PermissionError("Persistent acquisition database required")
    parent = os.stat(os.path.dirname(filename), follow_symlinks=False)
    root = os.fstat(directory_fd)
    if (parent.st_dev, parent.st_ino) != (root.st_dev, root.st_ino):
        raise PermissionError("Acquisition database directory mismatch")


def guarded_recover(guardian, db, directory_fd, request_id, revision, *, cancelled):
    """Mark one interrupted active row, only with exclusive cooperative ownership.

    Future acquisition workers must use the same dedicated DB directory lease
    for their entire lifetime, including teardown. No service launch exists in
    R2, and this does not prove a noncooperating process is absent.
    """
    epoch = _authorize(guardian, (RECOVER,))
    if cancelled():
        raise InterruptedError("Acquisition recovery cancelled")
    with worker_lease(directory_fd):
        _check_db_directory(db, directory_fd)
        return _transaction(guardian, db, RECOVER,
            lambda: queue.apply_event(db, request_id, revision, Event.INTERRUPT),
            cancelled=cancelled, epoch=epoch)
