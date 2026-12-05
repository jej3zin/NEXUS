from dataclasses import dataclass
from enum import Enum
from nexus.schema_objects import initialize_domain

class Decision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    APPROVAL_REQUIRED = "approval_required"

@dataclass(frozen=True)
class Policy:
    allowed: frozenset[str] = frozenset()
    approval_required: frozenset[str] = frozenset()

    def evaluate(self, action: str) -> Decision:
        if action in self.approval_required:
            return Decision.APPROVAL_REQUIRED
        if action in self.allowed:
            return Decision.ALLOW
        return Decision.DENY

    def require(self, action: str) -> None:
        if self.evaluate(action) != Decision.ALLOW:
            raise PermissionError(action)

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import logging
import os
import sqlite3
from threading import Event, Lock, RLock
from time import monotonic
from secrets import token_hex, token_urlsafe

logger = logging.getLogger(__name__)
STOP_EXEMPT = frozenset({"health.read", "guardian.read", "guardian.stop", "guardian.resume"})


@dataclass(frozen=True)
class Approval:
    action: str
    scope: str
    consumer: str
    expires: float
    epoch: int


class RuntimeGuardian:
    def __init__(self, path: Path, policy: Policy):
        self.path = path
        self.policy = policy
        self.lock = RLock()
        self.approvals = {}
        self._control_lock = Lock()
        self._stopped = Event()
        self._stop_path = path.with_name(path.name + ".guardian-stop")
        self.instance = token_hex(16)
        self.epoch = 0
        with closing(sqlite3.connect(path)) as db, db:
            initialize_domain(db, "guardian")
            if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()[0] or os.path.lexists(self._stop_path):
                self._stopped.set()

    def require(self, action: str, *, scope: str = "", approval: str | None = None,
                consumer: str = "controller") -> None:
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            epoch = self.epoch
            stopped = self._stopped.is_set()
            decision = self.policy.evaluate(action)
            if stopped and action not in STOP_EXEMPT:
                decision = Decision.DENY
            if decision == Decision.APPROVAL_REQUIRED and approval:
                grant = self.approvals.pop(approval, None)
                if (grant and grant.action == action and grant.scope == scope and grant.consumer == consumer
                        and grant.expires > monotonic() and grant.epoch == self.epoch):
                    decision = Decision.ALLOW
            audit_id = self._audit(db, action, decision.value)
        if decision != Decision.ALLOW or (
            action not in STOP_EXEMPT and (self._stopped.is_set() or self.epoch != epoch)
        ):
            if decision == Decision.ALLOW:
                # Keep the original event identity when revocation wins the final check.
                with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True, timeout=0.15)) as db, db:
                    db.execute("UPDATE guardian_audit SET decision='deny' WHERE id=?", (audit_id,))
            raise PermissionError(action)

    @staticmethod
    def _audit(db, action, decision):
        return db.execute("INSERT INTO guardian_audit(timestamp,action,decision) VALUES (?,?,?)",
                          (datetime.now(timezone.utc).isoformat(), action[:200], decision)).lastrowid

    def set_stopped(self, stopped: bool):
        action = "guardian.stop" if stopped else "guardian.resume"
        self.policy.require(action)
        if stopped:
            with self._control_lock:
                self._stopped.set()
                self.epoch += 1
                marker_error = None
                try:
                    fd = os.open(self._stop_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                except FileExistsError:
                    fd = None
                except OSError as error:
                    fd = None
                    marker_error = error
                if marker_error is None:
                    try:
                        if fd is not None:
                            os.close(fd)
                        self._sync_stop_directory()
                    except OSError as error:
                        marker_error = error
                try:
                    self._persist_state(action, True)
                except sqlite3.Error:
                    if marker_error is not None:
                        raise marker_error
                    logger.warning("Guardian stopped; could not persist SQLite audit")
            return

        with self.lock, self._control_lock:
            self._persist_state(action, False)
            self._stop_path.unlink(missing_ok=True)
            self._sync_stop_directory()
            self._stopped.clear()

    @contextmanager
    def observation_publication(self, epoch):
        """Linearize a staged diagnostic rename against emergency stop."""
        with self.lock, self._control_lock:
            if (self.epoch != epoch or self.status()["stopped"]
                    or any(self.policy.evaluate(action) != Decision.ALLOW
                           for action in ("resources.read", "linux.diagnostics.read"))):
                raise PermissionError("Diagnostic observation revoked")
            yield

    def _sync_stop_directory(self):
        descriptor = os.open(self._stop_path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _persist_state(self, action, stopped):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True, timeout=0.15)) as db, db:
            db.execute("UPDATE guardian_state SET stopped=? WHERE id=1", (int(stopped),))
            self._audit(db, action, "allow")

    def status(self):
        return {"stopped": self._stopped.is_set()}

    def audit(self, limit: int = 100, *, decision: str | None = None, action: str | None = None, before_id: int | None = None):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                """SELECT * FROM guardian_audit
                   WHERE (? IS NULL OR id < ?) AND (? IS NULL OR decision=?) AND (? IS NULL OR action=?)
                   ORDER BY id DESC LIMIT ?""",
                (before_id, before_id, decision, decision, action, action, max(1, min(limit, 100))),
            )]

    def approve(self, action: str, scope: str, *, consumer: str = "controller", ttl: int | None = None) -> str:
        # Trusted controller only; not exposed to models or HTTP clients.
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            if self.status()["stopped"] or self.policy.evaluate(action) != Decision.APPROVAL_REQUIRED:
                raise PermissionError(action)
            if not scope or len(scope) > 2048:
                raise ValueError("Invalid scope")
            if consumer not in {"controller", "compute.benchmark", "research.metadata", "research.document", "integration.github"}:
                raise ValueError("Unknown approval consumer")
            maximum = 15 if action in {"system.execute", "files.write"} else 60
            lifetime = maximum if ttl is None else ttl
            if type(lifetime) is not int or not 1 <= lifetime <= maximum:
                raise ValueError("Invalid approval lifetime")
            now = monotonic()
            self.approvals = {k:v for k,v in self.approvals.items() if v.expires > now and v.epoch == self.epoch}
            if len(self.approvals) >= 100:
                raise PermissionError("Approval capacity")
            token = token_urlsafe(32)
            epoch = self.epoch
            if self._stopped.is_set():
                raise PermissionError(action)
            self._audit(db, action, "approved")
            self.approvals[token] = Approval(action, scope, consumer, now+lifetime, epoch)
            return token
