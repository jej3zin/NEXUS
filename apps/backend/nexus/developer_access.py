"""Managed Developer admission; no approval issuance or execution entry point."""
from contextlib import closing, contextmanager
import fcntl
import os
from pathlib import Path
import sqlite3

from nexus.agent_controls import AgentControls
from nexus.guardian_storage import _canonical
from nexus.guardian import Decision
from nexus.managed_guardian import managed_identity
from nexus.schema import check_schema

ACTION = "developer.execute"
READ_ACTION = "developer.read"
RECORD_ACTION = "developer.records.write"


@contextmanager
def managed_operation(root, guardian, *, action=ACTION, approval_action=None):
    """Bind one operation to selected data, independent security and availability.

    Execution callers must be trusted controllers; the API uses
    only READ_ACTION or RECORD_ACTION for restricted records. This
    lease is an additional restriction, not approval of a sensitive action.
    Long operations must call the yielded check during work and before effects.
    """
    if action not in {ACTION, READ_ACTION, RECORD_ACTION}:
        raise PermissionError("Unknown Developer admission action")
    # Learning publishers have read admission plus a separate learning.write
    # permission and one narrowly scoped approval. No general write authority
    # is added to read admission.
    if approval_action is not None and (not isinstance(approval_action, str)
            or not approval_action.startswith("developer.") or approval_action == ACTION
            or (action != ACTION and not (action == READ_ACTION and approval_action in {
                "developer.learning.record", "developer.learning.functional"}))):
        raise PermissionError("Invalid Developer approval action")
    root = Path(root)
    if not root.is_absolute():
        raise PermissionError("Canonical Foundation data required")
    identity = managed_identity(root)
    if (identity is None or not guardian.shared_control
            or guardian.path != identity.security_root / "guardian.db"):
        raise PermissionError("Managed Developer requires independent Guardian")
    db_path = root / "nexus.db"
    expected = _canonical(root, True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    active = True
    try:
        current = os.fstat(fd)
        if (current.st_dev, current.st_ino) != (expected.st_dev, expected.st_ino):
            raise PermissionError("Foundation directory changed")
        # Hold the same directory lease as the backend, excluding managed
        # backup/preparation until this cooperating writer has finished.
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        check_schema(db_path)
        meta = _canonical(db_path)
        db_identity = (meta.st_dev, meta.st_ino)
        controls = AgentControls(db_path, initialize=False)

        def ticket():
            if managed_identity(root) != identity:
                raise PermissionError("Managed release changed")
            info = _canonical(root, True)
            if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
                raise PermissionError("Foundation directory changed")
            info = _canonical(db_path)
            if (info.st_dev, info.st_ino) != db_identity:
                raise PermissionError("Foundation database changed")
            if guardian.status()["stopped"]:
                raise PermissionError("Guardian stopped")
            generation, epoch = guardian.stop_generation(), guardian.epoch
            guardian.policy.require(action)
            with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=0.15)) as db:
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                availability = controls.ticket("developer", db)
            if type(availability) is not int or availability < 0:
                raise PermissionError("Invalid Developer availability revision")
            # Availability is a separate SQLite read; the policy may have
            # changed while it was in progress without advancing the epoch.
            # Recheck authorization and file identity after that read, without
            # holding the Guardian lock across the application DB transaction.
            with guardian.lock:
                if (guardian.status()["stopped"] or guardian.stop_generation() != generation
                        or guardian.epoch != epoch or managed_identity(root) != identity):
                    raise PermissionError("Developer authorization changed")
                guardian.policy.require(action)
                if (approval_action is not None
                        and guardian.policy.evaluate(approval_action) != Decision.APPROVAL_REQUIRED):
                    raise PermissionError("Developer operation approval policy changed")
                info = _canonical(root, True)
                if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
                    raise PermissionError("Foundation directory changed")
                info = _canonical(db_path)
                if (info.st_dev, info.st_ino) != db_identity:
                    raise PermissionError("Foundation database changed")
                return generation, epoch, availability

        original = ticket()
        guardian.require(action)

        def check():
            if not active or ticket() != original:
                raise PermissionError("Developer operation revoked")

        check()
        yield check
        check()
    finally:
        active = False
        os.close(fd)
