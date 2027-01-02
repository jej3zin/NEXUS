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
from time import monotonic, sleep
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
    def __init__(self, path: Path, policy: Policy, *, shared_control: bool = False):
        self.path = path
        self.shared_control = shared_control
        self._generation_lock = Lock()
        self._generation = None
        self._shared_state = None
        self._shared_identity = None
        self._shared_invalidated = False
        self._epoch = 0
        if shared_control:
            # Only explicitly provisioned, private security storage is eligible.
            # Do not silently turn an ordinary profile into a shared controller.
            parent, info = path.parent.lstat(), path.lstat()
            if (not path.is_absolute() or not stat.S_ISDIR(parent.st_mode)
                    or parent.st_uid != os.getuid() or parent.st_mode & 0o077
                    or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise PermissionError("Unsafe shared Guardian storage")
            self._shared_identity = (info.st_dev, info.st_ino)
        self.policy = policy
        self.lock = RLock()
        self.approvals = {}
        # Standing Dot consent is runtime-local; never restored as authority.
        self.dot_permissions = {}
        self._control_lock = Lock()
        self._stopped = Event()
        self._stop_path = path.with_name(path.name + ".guardian-stop")
        self.instance = token_hex(16)
        self._control_path = path.with_name(path.name + ".guardian-control")
        if shared_control:
            # Provisioning/migration is a distinct reviewed operation.
            # Never create missing tables or reopen a replaced security DB.
            self._refresh_shared()
            if self._generation is None:
                raise PermissionError("Shared Guardian state unavailable")
        else:
            with closing(sqlite3.connect(path)) as db, db:
                initialize_domain(db, "guardian")
                if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()[0] or os.path.lexists(self._stop_path):
                    self._stopped.set()

    def _check_shared_identity(self):
        parent, info = self.path.parent.lstat(), self.path.lstat()
        if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid()
                or parent.st_mode & 0o077 or not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid() or info.st_mode & 0o077
                or info.st_nlink != 1 or (info.st_dev, info.st_ino) != self._shared_identity):
            raise PermissionError("Shared Guardian identity changed")

    def _shared_snapshot(self):
        self._check_shared_identity()
        before = os.path.lexists(self._stop_path)
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=0.15)) as db:
            row = db.execute(
                "SELECT stopped, (SELECT COALESCE(MAX(id),0) FROM guardian_audit "
                "WHERE action IN ('guardian.stop','guardian.resume') AND decision='allow') "
                "FROM guardian_state WHERE id=1").fetchone()
        self._check_shared_identity()
        if row is None or row[0] not in (0, 1) or type(row[1]) is not int or row[1] < 0:
            raise ValueError("Invalid shared Guardian state")
        return row[1], bool(row[0] or before or os.path.lexists(self._stop_path))

    def _refresh_shared(self, *, strict=False):
        # Independent of self.lock: emergency stop must not wait for a
        # running authorization/audit operation to release that lock.
        with self._generation_lock:
            try:
                if self._shared_invalidated:
                    raise PermissionError("Shared Guardian requires reviewed restart")
                try:
                    generation, stopped = self._shared_snapshot()
                except (FileNotFoundError, PermissionError):
                    self._shared_invalidated = True
                    raise
                if self._generation is not None and generation < self._generation:
                    self._shared_invalidated = True
                    raise PermissionError("Shared Guardian generation regressed")
            except (OSError, sqlite3.Error, ValueError) as error:
                if self._shared_state != "unavailable":
                    self._epoch += 1
                    # Log the bounded failure classification, never database paths,
                    # raw exception text, approvals or user content.
                    logger.warning("Shared Guardian unavailable: %s sqlite_code=%s",
                                   type(error).__name__,
                                   getattr(error, "sqlite_errorcode", None))
                self._shared_state = "unavailable"
                if strict:
                    raise PermissionError("Shared Guardian state unavailable") from error
                return True
            state = "stopped" if stopped else "running"
            if self._generation is not None and (generation != self._generation or state != self._shared_state):
                self._epoch += 1
            self._generation, self._shared_state = generation, state
            return stopped

    @property
    def epoch(self):
        if self.shared_control:
            self._refresh_shared()
        return self._epoch

    def stop_generation(self):
        """Persistent revocation generation for the independent Local CI supervisor."""
        if not self.shared_control:
            raise PermissionError("Shared Guardian provisioning required")
        self._refresh_shared(strict=True)
        with self._generation_lock:
            return self._generation

    @contextmanager
    def _shared_control(self):
        if self.shared_control and self._shared_invalidated:
            raise PermissionError("Shared Guardian requires reviewed restart")
        if not self.shared_control:
            yield
            return
        self._check_shared_identity()
        fd = os.open(self._control_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise PermissionError("Unsafe shared Guardian lock")
            deadline = monotonic() + 1
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if monotonic() >= deadline:
                        raise TimeoutError("Shared Guardian control busy")
                    sleep(0.01)
            self._check_shared_identity()
            yield
        finally:
            os.close(fd)

    def require(self, action: str, *, scope: str = "", approval: str | None = None,
                consumer: str = "controller") -> None:
        if self.shared_control:
            self._refresh_shared(strict=True)
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            stopped = self.status()["stopped"]
            epoch = self.epoch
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
            action not in STOP_EXEMPT and (self.status()["stopped"] or self.epoch != epoch)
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
                with self._generation_lock:
                    self._epoch += 1
                # Keep the local latch if neither durable path succeeds or
                # the shared lease or final state check fails.
                with self._shared_control():
                    self._record_stop(action)
                    if self.shared_control:
                        self._refresh_shared(strict=True)
                        self._stopped.clear()
            return

        with self.lock, self._control_lock, self._shared_control():
            # Require a readable, non-regressed generation before shared resume.
            if self.shared_control:
                self._refresh_shared(strict=True)
            self._persist_state(action, False)
            self._stop_path.unlink(missing_ok=True)
            self._sync_stop_directory()
            if self.shared_control:
                self._refresh_shared(strict=True)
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
        # Try the marker first. Retry only a rolled-back BUSY write,
        # once, under the same control lease and with the same SQLite timeout.
        for attempt in range(2):
            try:
                self._persist_state(action, True)
                return
            except sqlite3.Error as error:
                code = getattr(error, "sqlite_errorcode", None)
                if self.shared_control and attempt == 0 and code == sqlite3.SQLITE_BUSY:
                    self._check_shared_identity()
                    continue
                if marker_error is not None:
                    raise marker_error
                logger.warning("Guardian stopped; could not persist SQLite audit: %s sqlite_code=%s",
                               type(error).__name__, code)
                return

    @contextmanager
    def authorized_publication(self, epoch, actions):
        """Linearize final trusted-controller publication against emergency stop.

        Not an approval or an entry point for arbitrary code. Only previously
        authorized, explicitly allowed actions may use this short final lease.
        """
        with self.lock, self._control_lock, self._shared_control():
            if (not actions or self.epoch != epoch or self.status()["stopped"]
                    or any(self.policy.evaluate(action) != Decision.ALLOW for action in actions)):
                raise PermissionError("Publication revoked")
            yield

    @contextmanager
    def observation_publication(self, epoch):
        with self.authorized_publication(epoch, ("resources.read", "linux.diagnostics.read")):
            yield

    def _sync_stop_directory(self):
        descriptor = os.open(self._stop_path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _reconcile_stop_marker(self, db):
        """Account for an effective marker-only stop before an authorized resume."""
        try:
            marker = self._stop_path.lstat()
        except FileNotFoundError:
            return False
        if (not stat.S_ISREG(marker.st_mode) or marker.st_uid != os.getuid()
                or marker.st_mode & 0o077 or marker.st_nlink != 1 or marker.st_size):
            raise PermissionError("Unsafe shared Guardian stop marker")
        # A persisted stop already has its audit entry. As in provisioning,
        # timestamp recovery at observation, never invent an earlier request time.
        if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone() == (0,):
            self._audit(db, "guardian.stop", "allow")
            return True
        return False

    def _persist_state(self, action, stopped):
        recovered = False
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True, timeout=0.15)) as db, db:
            if self.shared_control and not stopped:
                db.execute("BEGIN IMMEDIATE")
                self._check_shared_identity()
                recovered = self._reconcile_stop_marker(db)
            changed = db.execute("UPDATE guardian_state SET stopped=? WHERE id=1", (int(stopped),))
            if self.shared_control and changed.rowcount != 1:
                raise PermissionError("Guardian state unavailable")
            self._audit(db, action, "allow")
        if recovered:
            logger.warning("Shared Guardian marker-only stop recorded during explicit resume")

    def status(self):
        shared_stopped = self._refresh_shared() if self.shared_control else False
        return {"stopped": self._stopped.is_set() or shared_stopped}

    def audit(self, limit: int = 100, *, decision: str | None = None, action: str | None = None, before_id: int | None = None):
        if self.shared_control:
            self._refresh_shared(strict=True)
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
        if self.shared_control:
            self._refresh_shared(strict=True)
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            if self.status()["stopped"] or self.policy.evaluate(action) != Decision.APPROVAL_REQUIRED:
                raise PermissionError(action)
            if not scope or len(scope) > 2048:
                raise ValueError("Invalid scope")
            research_consumers = {"research.release", "research.discovery", "research.comparison"}
            if consumer in research_consumers:
                if action != "network.external":
                    raise PermissionError("Research approval is restricted to external network reads")
            elif consumer == "developer.endurance":
                if action != "developer.endurance.run" or not self.shared_control:
                    raise PermissionError("G6 requires a dedicated shared Guardian approval")
            elif consumer not in {"controller", "compute.benchmark", "research.metadata", "research.document", "integration.github", "local_update.validate"}:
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
            if self.status()["stopped"] or self.epoch != epoch:
                raise PermissionError(action)
            self._audit(db, action, "approved")
            self.approvals[token] = Approval(action, scope, consumer, now+lifetime, epoch)
            return token
