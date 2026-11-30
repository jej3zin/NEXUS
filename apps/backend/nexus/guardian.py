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
import fcntl
import stat
from datetime import datetime, timezone
from pathlib import Path
import logging
import os
import sqlite3
from threading import Event, Lock, RLock
from time import monotonic
from secrets import token_urlsafe

logger = logging.getLogger(__name__)
STOP_EXEMPT = frozenset({"health.read", "guardian.read", "guardian.stop", "guardian.resume"})


class RuntimeGuardian:
    def __init__(self, path: Path, policy: Policy):
        self.path = path
        self.policy = policy
        self.lock = RLock()
        self.approvals = {}
        self._control_lock = Lock()
        self._stopped = Event()
        self._stop_path = path.with_name(path.name + ".guardian-stop")
        self._control_path = path.with_name(path.name + ".guardian-control")
        self.epoch = 0
        with closing(sqlite3.connect(path)) as db, db:
            initialize_domain(db, "guardian")
            if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()[0] or os.path.lexists(self._stop_path):
                self._stopped.set()

    @staticmethod
    def _stop_generation(db):
        # Resume invalidates grants even after a marker-only stop.
        return db.execute(
            "SELECT COALESCE(MAX(id), 0) FROM guardian_audit "
            "WHERE action IN ('guardian.stop','guardian.resume') AND decision='allow'"
        ).fetchone()[0]

    def stop_generation(self):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db:
            return self._stop_generation(db)

    def _is_stopped(self, db):
        if self._stopped.is_set() or os.path.lexists(self._stop_path):
            return True
        return db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() != (0,)

    def require(self, action: str, *, scope: str = "", approval: str | None = None) -> None:
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            epoch = self.epoch
            generation = self._stop_generation(db)
            decision = self.policy.evaluate(action)
            if self._is_stopped(db) and action not in STOP_EXEMPT:
                decision = Decision.DENY
            if decision == Decision.APPROVAL_REQUIRED and approval:
                grant = self.approvals.pop(approval, None)
                if (grant and grant[:2] == (action, scope) and grant[2] > monotonic()
                        and grant[3:] == (epoch, generation)):
                    decision = Decision.ALLOW
            self._audit(db, action, decision.value)
        if decision != Decision.ALLOW or (
            action not in STOP_EXEMPT and
            (self.status()["stopped"] or self.epoch != epoch
             or self.stop_generation() != generation)
        ):
            raise PermissionError(action)

    @staticmethod
    def _audit(db, action, decision):
        db.execute("INSERT INTO guardian_audit(timestamp,action,decision) VALUES (?,?,?)",
                   (datetime.now(timezone.utc).isoformat(), action[:200], decision))

    @contextmanager
    def _shared_control(self):
        fd = os.open(self._control_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                raise PermissionError("Unsafe Guardian control lock")
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def set_stopped(self, stopped: bool):
        action = "guardian.stop" if stopped else "guardian.resume"
        self.policy.require(action)
        if stopped:
            with self._control_lock:
                self._stopped.set()
                self.epoch += 1
                with self._shared_control():
                    self._record_stop(action)
            return

        with self.lock, self._control_lock, self._shared_control():
            self._persist_state(action, False)
            self._stop_path.unlink(missing_ok=True)
            self._sync_stop_directory()
            self._stopped.clear()

    def _record_stop(self, action):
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
        if self._stopped.is_set() or os.path.lexists(self._stop_path):
            return {"stopped": True}
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
            return {"stopped": self._is_stopped(db)}

    def audit(self, limit: int = 100):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("SELECT * FROM guardian_audit ORDER BY id DESC LIMIT ?", (max(1,min(limit,100)),))]

    def approve(self, action: str, scope: str) -> str:
        # Trusted controller only; not exposed to models or HTTP clients.
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            epoch = self.epoch
            generation = self._stop_generation(db)
            if self._is_stopped(db) or self.policy.evaluate(action) != Decision.APPROVAL_REQUIRED:
                raise PermissionError(action)
            if not scope or len(scope) > 2048:
                raise ValueError("Invalid scope")
            self.approvals = {k:v for k,v in self.approvals.items()
                              if v[2] > monotonic() and v[3:] == (epoch, generation)}
            if len(self.approvals) >= 100:
                raise PermissionError("Approval capacity")
            token = token_urlsafe(32)
            self._audit(db, action, "approved")
            self.approvals[token] = (action, scope, monotonic()+60, epoch, generation)
        if self.status()["stopped"] or self.epoch != epoch or self.stop_generation() != generation:
            with self.lock:
                self.approvals.pop(token, None)
            raise PermissionError(action)
        return token
