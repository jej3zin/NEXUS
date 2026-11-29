"""Offline, human-operated change review ledger. No execution or deployment."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_PATH = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*(?:/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*)*")
CHECKS = frozenset({"unit", "regression", "security", "review"})
FINAL = frozenset({"reviewed", "rejected", "cancelled"})


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise ValueError("Invalid text")
    return value.strip()


def _sha(value):
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ValueError("Full lowercase commit or evidence digest required")
    return value


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _digest(value):
    return sha256(_canonical(value).encode("ascii")).hexdigest()


def _path(value):
    if not isinstance(value, str) or len(value) > 240 or not _PATH.fullmatch(value):
        raise ValueError("Invalid repository-relative path")
    return value


class ReviewLedger:
    """Trusted maintenance controller only; never register as an agent tool.

    Stores declarations, not verified Git/test results. A reviewed record is
    not a grant, executable instruction, or permission to deploy.
    """

    def __init__(self, database: Path, *, allowed_paths: frozenset[str]):
        self.database = Path(database)
        # Exact, controller-supplied paths; empty scope denies every proposal.
        self.allowed_paths = frozenset(_path(p) for p in allowed_paths)
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS selfdev_proposals (
                id TEXT PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('pending','reviewed','rejected','cancelled'))
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS selfdev_events (
                id INTEGER PRIMARY KEY, proposal_id TEXT NOT NULL,
                timestamp TEXT NOT NULL, event TEXT NOT NULL, details TEXT NOT NULL,
                FOREIGN KEY(proposal_id) REFERENCES selfdev_proposals(id)
            )""")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.database, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _event(db, proposal_id, event, details):
        db.execute("INSERT INTO selfdev_events(proposal_id,timestamp,event,details) VALUES (?,?,?,?)",
                   (proposal_id, datetime.now(timezone.utc).isoformat(), event, _canonical(details)))

    def submit(self, *, objective, rationale, risk, base_sha, candidate_sha, paths, provenance):
        if not isinstance(paths, (list, tuple)) or not 1 <= len(paths) <= 20:
            raise ValueError("Expected 1–20 changed paths")
        paths = sorted(_path(p) for p in paths)
        if len(set(paths)) != len(paths):
            raise ValueError("Duplicate paths")
        if not set(paths) <= self.allowed_paths:
            raise PermissionError("Path outside maintenance scope")
        base_sha, candidate_sha = _sha(base_sha), _sha(candidate_sha)
        if base_sha == candidate_sha or len(base_sha) != len(candidate_sha):
            raise ValueError("Distinct commits in the same hash format required")
        if risk not in ("low", "medium", "high"):
            raise ValueError("Invalid risk")
        payload = dict(objective=_text(objective, 500), rationale=_text(rationale, 2000),
                       risk=risk, base_sha=base_sha, candidate_sha=candidate_sha,
                       paths=paths, provenance=_text(provenance, 2000))
        digest, proposal_id = _digest(payload), str(uuid4())
        with self._transaction() as db:
            db.execute("INSERT INTO selfdev_proposals VALUES (?,?,?, 'pending')",
                       (proposal_id, _canonical(payload), digest))
            self._event(db, proposal_id, "submitted", {"digest": digest})
        return self.get(proposal_id)

    @staticmethod
    def _load(db, proposal_id):
        row = db.execute("SELECT * FROM selfdev_proposals WHERE id=?", (proposal_id,)).fetchone()
        if row is None:
            raise KeyError(proposal_id)
        payload = json.loads(row["payload"])
        if _digest(payload) != row["digest"]:
            raise ValueError("Proposal integrity check failed")
        return dict(id=row["id"], state=row["state"], digest=row["digest"], payload=payload)

    def get(self, proposal_id):
        with self._transaction() as db:
            return self._load(db, proposal_id)

    def events(self, proposal_id):
        with self._transaction() as db:
            self._load(db, proposal_id)
            return [dict(row) for row in db.execute(
                "SELECT timestamp,event,details FROM selfdev_events WHERE proposal_id=? ORDER BY id",
                (proposal_id,))]

    def record_review(self, proposal_id, *, expected_digest, candidate_sha, decision, reviewer, notes, evidence=None):
        """Record a human review supplied by a trusted caller; no auth by name."""
        if decision not in FINAL:
            raise ValueError("Invalid review decision")
        reviewer, notes = _text(reviewer, 120), _text(notes, 2000)
        if decision == "reviewed":
            if not isinstance(evidence, dict) or set(evidence) != CHECKS:
                raise ValueError("All independent check references required")
            for check in evidence.values():
                if not isinstance(check, dict) or set(check) != {"passed", "sha256"}:
                    raise ValueError("Invalid evidence")
                if check["passed"] is not True or len(_sha(check["sha256"])) != 64:
                    raise ValueError("Passing evidence digest required")
        elif evidence is not None:
            raise ValueError("Evidence only accepted for completed review")
        with self._transaction() as db:
            proposal = self._load(db, proposal_id)
            if proposal["state"] != "pending":
                raise ValueError("Terminal proposal")
            if proposal["digest"] != expected_digest or proposal["payload"]["candidate_sha"] != candidate_sha:
                raise ValueError("Review does not match immutable candidate")
            if decision == "reviewed" and not set(proposal["payload"]["paths"]) <= self.allowed_paths:
                raise PermissionError("Maintenance scope revoked")
            db.execute("UPDATE selfdev_proposals SET state=? WHERE id=?", (decision, proposal_id))
            self._event(db, proposal_id, decision, dict(reviewer=reviewer, notes=notes,
                        digest=expected_digest, candidate_sha=candidate_sha, evidence=evidence))
        return self.get(proposal_id)
