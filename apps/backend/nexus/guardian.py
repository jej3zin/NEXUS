from dataclasses import dataclass
from enum import Enum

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

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from threading import RLock
from time import monotonic
from secrets import token_urlsafe

class RuntimeGuardian:
    def __init__(self, path: Path, policy: Policy):
        self.path = path
        self.policy = policy
        self.lock = RLock()
        self.approvals = {}
        self.epoch = 0
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS guardian_audit (id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS guardian_state (id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO guardian_state VALUES (1,0)")

    def require(self, action: str, *, scope: str = "", approval: str | None = None) -> None:
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            stopped = db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()[0]
            decision = self.policy.evaluate(action)
            if stopped and action not in {"health.read", "guardian.read", "guardian.stop", "guardian.resume"}:
                decision = Decision.DENY
            if decision == Decision.APPROVAL_REQUIRED and approval:
                grant = self.approvals.pop(approval, None)
                if grant and grant[:2] == (action, scope) and grant[2] > monotonic() and grant[3] == self._stop_generation(db):
                    decision = Decision.ALLOW
            self._audit(db, action, decision.value)
        if decision != Decision.ALLOW:
            raise PermissionError(action)

    @staticmethod
    def _audit(db, action, decision):
        db.execute("INSERT INTO guardian_audit(timestamp,action,decision) VALUES (?,?,?)",
                   (datetime.now(timezone.utc).isoformat(), action[:200], decision))

    def set_stopped(self, stopped: bool):
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            action = "guardian.stop" if stopped else "guardian.resume"
            self.policy.require(action)
            db.execute("UPDATE guardian_state SET stopped=? WHERE id=1", (int(stopped),))
            self._audit(db, action, "allow")
            if stopped:
                self.approvals.clear()
                self.epoch += 1

    @staticmethod
    def _stop_generation(db):
        return db.execute("SELECT COALESCE(MAX(id), 0) FROM guardian_audit WHERE action = ? AND decision = ?",
                          ("guardian.stop", "allow")).fetchone()[0]

    def stop_generation(self):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db:
            return self._stop_generation(db)

    def status(self):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db:
            return {"stopped": bool(db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()[0])}

    def audit(self, limit: int = 100):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute("SELECT * FROM guardian_audit ORDER BY id DESC LIMIT ?", (max(1,min(limit,100)),))]

    def approve(self, action: str, scope: str) -> str:
        # Trusted controller only; not exposed to models or HTTP clients.
        with self.lock, closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()[0] or self.policy.evaluate(action) != Decision.APPROVAL_REQUIRED:
                raise PermissionError(action)
            if not scope or len(scope) > 2048:
                raise ValueError("Invalid scope")
            self.approvals = {k:v for k,v in self.approvals.items() if v[2] > monotonic()}
            if len(self.approvals) >= 100:
                raise PermissionError("Approval capacity")
            token = token_urlsafe(32)
            self._audit(db, action, "approved")
            self.approvals[token] = (action, scope, monotonic()+60, self._stop_generation(db))
            return token
