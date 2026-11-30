"""Bounded private evidence storage for the trusted maintenance process.

Digests detect accidental changes, not malicious database rewriting. Raw logs
may contain sensitive data and must never be exposed to agents automatically.
The caller supplies an already provisioned, independently protected journal.
"""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3

from nexus.selfdev_process import MAX_LOG_BYTES, ProcessReport
from nexus.selfdev_startup import _session
from nexus.selfdev_validation_plan import CHECKS

WRITE_ACTION = "selfdev.startup.artifact.write"
READ_ACTION = "selfdev.startup.artifact.read"
MAX_RECORDS = 256
NAMES = frozenset(check.name for check in CHECKS)
OUTCOMES = frozenset({"passed", "failed", "timeout", "cancelled", "unavailable"})


def _digest(session, revision, name, report):
    metadata = json.dumps([session, revision, name, report.outcome, report.returncode,
                           report.truncated], separators=(",", ":")).encode("ascii")
    return sha256(metadata + b"\x00" + report.output).hexdigest()


def _validate(name, report):
    if name not in NAMES or not isinstance(report, ProcessReport):
        raise ValueError("Invalid evidence")
    if (not isinstance(report.outcome, str) or report.outcome not in OUTCOMES
            or type(report.output) is not bytes or len(report.output) > MAX_LOG_BYTES
            or type(report.truncated) is not bool
            or (report.returncode is not None and (type(report.returncode) is not int
                or not -2147483648 <= report.returncode <= 2147483647))):
        raise ValueError("Invalid process report")
    if report.outcome == "passed" and report.returncode != 0:
        raise ValueError("Inconsistent successful report")


class StartupArtifacts:
    def __init__(self, journal, guardian, *, check_storage):
        self.journal = journal
        self.guardian = guardian
        self.check_storage = check_storage

    def _require(self, action):
        self.check_storage()
        self.guardian.require(action)

    def initialize(self):
        self._require(WRITE_ACTION)
        with closing(self.journal._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS selfdev_startup_artifacts (
                session TEXT NOT NULL, revision TEXT NOT NULL, name TEXT NOT NULL,
                outcome TEXT NOT NULL, returncode INTEGER, output BLOB NOT NULL,
                truncated INTEGER NOT NULL, digest TEXT NOT NULL,
                PRIMARY KEY(session, name))""")

    def record(self, session, revision, name, report):
        session = _session(session)
        _validate(name, report)
        self._require(WRITE_ACTION)
        with closing(self.journal._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            run = self.journal._record(db, session)
            if run["state"] != "running" or run["revision"] != revision:
                raise ValueError("Evidence must match an active revision")
            if db.execute("SELECT COUNT(*) FROM selfdev_startup_artifacts").fetchone()[0] >= MAX_RECORDS:
                raise ValueError("Artifact retention limit reached")
            digest = _digest(session, revision, name, report)
            try:
                db.execute("INSERT INTO selfdev_startup_artifacts VALUES (?,?,?,?,?,?,?,?)",
                           (session, revision, name, report.outcome, report.returncode,
                            report.output, int(report.truncated), digest))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Artifact already recorded") from exc
        return digest

    def read(self, session, name):
        session = _session(session)
        if name not in NAMES:
            raise ValueError("Unknown check")
        self._require(READ_ACTION)
        with closing(self.journal._connect(readonly=True)) as db:
            db.execute("BEGIN")
            run = self.journal._record(db, session)
            row = db.execute("SELECT session,revision,name,outcome,returncode,truncated,digest,"
                             "length(output) AS size, CASE WHEN length(output)<=? THEN output END AS output "
                             "FROM selfdev_startup_artifacts WHERE session=? AND name=?",
                             (MAX_LOG_BYTES, session, name)).fetchone()
            if row is None:
                raise KeyError(name)
            if row["revision"] != run["revision"] or row["truncated"] not in (0, 1):
                raise ValueError("Artifact metadata mismatch")
            report = ProcessReport(row["outcome"], row["returncode"], row["output"], bool(row["truncated"]))
            _validate(name, report)
            if _digest(session, row["revision"], name, report) != row["digest"]:
                raise ValueError("Artifact digest mismatch")
        self._require(READ_ACTION)
        return report
