"""Local startup validation journal for a trusted maintenance controller.

No execution, approval, agent API, or notification delivery is granted here.
"""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import sqlite3
from uuid import UUID

from nexus.selfdev_environment import validate_environment

CHECKS = ("integrity", "backend", "frontend", "desktop", "integration", "security")
OUTCOMES = frozenset({"passed", "failed", "unavailable"})
TERMINAL = frozenset({"passed", "failed", "incomplete", "blocked", "cancelled"})


def _now():
    return datetime.now(timezone.utc).isoformat()


def _session(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Invalid startup session")
    return value


class StartupJournal:
    """One run per session, one active run per journal, durable terminal results."""

    def __init__(self, database: Path, *, initialize=True):
        self.database = Path(database)
        if not initialize:
            return
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS selfdev_startup (
                session TEXT PRIMARY KEY, revision TEXT NOT NULL,
                state TEXT NOT NULL, started TEXT NOT NULL,
                ended TEXT, checks TEXT NOT NULL DEFAULT '{}')""")
            db.execute("""CREATE TABLE IF NOT EXISTS selfdev_startup_environment (
                session TEXT PRIMARY KEY REFERENCES selfdev_startup(session),
                receipt TEXT NOT NULL)""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS selfdev_startup_single_run
                ON selfdev_startup(state) WHERE state = 'running'""")

    def _connect(self, *, readonly=False):
        mode = "ro" if readonly else "rw"
        db = sqlite3.connect(self.database.resolve().as_uri() + "?mode=" + mode, uri=True)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _record(db, session):
        row = db.execute("SELECT * FROM selfdev_startup WHERE session=?", (session,)).fetchone()
        if row is None:
            raise KeyError(session)
        result = dict(row)
        result["checks"] = json.loads(result["checks"])
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='selfdev_startup_environment'").fetchone():
            receipt = db.execute("SELECT receipt FROM selfdev_startup_environment WHERE session=?", (session,)).fetchone()
            if receipt is not None:
                result["environment"] = validate_environment(json.loads(receipt[0]))
        return result

    def start(self, session, revision, *, environment=None):
        session = _session(session)
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
            raise ValueError("Expected full revision digest")
        environment = validate_environment(environment) if environment is not None else None
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT revision FROM selfdev_startup WHERE session=?", (session,)).fetchone()
            if existing is not None:
                if existing["revision"] != revision:
                    raise ValueError("Session revision changed")
                if self._record(db, session).get("environment") != environment:
                    raise ValueError("Session environment changed")
                return False
            if db.execute("SELECT 1 FROM selfdev_startup WHERE state='running'").fetchone():
                return False
            db.execute("INSERT INTO selfdev_startup(session,revision,state,started) VALUES(?,?,?,?)",
                       (session, revision, "running", _now()))
            if environment is not None:
                db.execute("INSERT INTO selfdev_startup_environment VALUES (?,?)",
                           (session, json.dumps(environment, sort_keys=True)))
            return True

    def finish(self, session, checks, *, interruption=None):
        session = _session(session)
        if not isinstance(checks, dict) or any(k not in CHECKS or not isinstance(v, str) or v not in OUTCOMES
                                               for k, v in checks.items()):
            raise ValueError("Invalid check results")
        if interruption not in (None, "blocked", "cancelled"):
            raise ValueError("Invalid interruption")
        if "failed" in checks.values():
            state = "failed"
        elif interruption:
            state = interruption
        elif all(checks.get(k) == "passed" for k in CHECKS):
            state = "passed"
        else:
            state = "incomplete"
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = self._record(db, session)
            if any(checks.get(k) != v for k, v in prior["checks"].items()):
                raise ValueError("Recorded check cannot be changed or removed")
            result = db.execute("UPDATE selfdev_startup SET state=?,ended=?,checks=? WHERE session=? AND state='running'",
                                (state, _now(), json.dumps(checks, sort_keys=True), session))
            if result.rowcount != 1:
                raise ValueError("Session not running")
            return self._record(db, session)

    def get(self, session):
        with closing(self._connect()) as db:
            return self._record(db, _session(session))

    def record_check(self, session, check, outcome):
        """Persist one immutable check result before starting the next check."""
        session = _session(session)
        if check not in CHECKS or not isinstance(outcome, str) or outcome not in OUTCOMES:
            raise ValueError("Invalid check result")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            record = self._record(db, session)
            if record["state"] != "running" or check in record["checks"]:
                raise ValueError("Check not writable")
            record["checks"][check] = outcome
            db.execute("UPDATE selfdev_startup SET checks=? WHERE session=?",
                       (json.dumps(record["checks"], sort_keys=True), session))

    def running(self):
        with closing(self._connect()) as db:
            row = db.execute("SELECT session FROM selfdev_startup WHERE state='running'").fetchone()
            return self._record(db, row["session"]) if row else None

    def recent_results(self, limit=20):
        """Durable notification source; consumers deduplicate by session UUID."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Invalid result limit")
        with closing(self._connect(readonly=True)) as db:
            db.execute("BEGIN")
            rows = db.execute("SELECT session FROM selfdev_startup WHERE ended IS NOT NULL "
                              "ORDER BY ended DESC, session DESC LIMIT ?", (limit,)).fetchall()
            return [self._record(db, row["session"]) for row in rows]
