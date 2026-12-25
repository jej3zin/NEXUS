"""Authorized review and blocked-release evaluation (no export or execution).

The current scanner cannot attest complete coverage. No caller-provided
approval, clean verdict, or receipt can bypass that limitation.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import os
import re
from uuid import uuid4

from .library_catalog_guardian import _authorize, _cancelled
from .library_quarantine_guardian import REVIEW, RELEASE
from .library_quarantine_state import State, Event
from .library_scanner_contract import Evidence, Verdict, validate_evidence, scan_event
from .library_scanner_input import verified_input

_ID = re.compile(r"[0-9a-f]{32}", re.ASCII)
_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)
_MAX_REVIEW_BYTES = 64 * 1024**2


class ReviewIntent(str, Enum):
    KEEP_QUARANTINED = "keep_quarantined"
    REQUEST_RELEASE = "request_release"


class Blocker(str, Enum):
    DETECTED = "detected"
    SUSPICIOUS = "suspicious"
    INCONCLUSIVE = "inconclusive"
    NO_CURRENT_EVIDENCE = "no_current_evidence"
    POLICY_MISMATCH = "policy_mismatch"
    COVERAGE_UNQUALIFIED = "coverage_unqualified"
    REVIEW_KEEP = "review_keep_quarantined"


@dataclass(frozen=True)
class ReviewReceipt:
    review_id: str
    item_id: str
    revision: int
    intent: ReviewIntent
    blocker: Blocker


@dataclass(frozen=True)
class ReleaseEvaluation:
    evaluation_id: str
    review_id: str
    blocker: Blocker
    allowed: bool = field(default=False, init=False)


@dataclass(frozen=True)
class _Snapshot:
    item: str
    revision: int
    digest: str
    size: int
    state: State
    object_name: str
    evidence_hash: str
    fingerprint: str
    blocker: Blocker


def initialize_reviews(db):
    """Explicit additive initialization in the isolated schema, not a route."""
    if db.in_transaction or db.execute("PRAGMA user_version").fetchone()[0] != 1:
        raise RuntimeError("Expected initialized idle quarantine database")
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS quarantine_reviews(
            id TEXT PRIMARY KEY, item_id TEXT NOT NULL, revision INTEGER NOT NULL,
            sha256 TEXT NOT NULL, size INTEGER NOT NULL, state TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL, policy_id TEXT NOT NULL,
            intent TEXT NOT NULL, blocker TEXT NOT NULL,
            snapshot_sha256 TEXT NOT NULL, created_at TEXT NOT NULL
        ) WITHOUT ROWID""")
        db.execute("""CREATE TABLE IF NOT EXISTS quarantine_release_evaluations(
            id TEXT PRIMARY KEY, review_id TEXT NOT NULL, item_id TEXT NOT NULL,
            revision INTEGER NOT NULL, blocker TEXT NOT NULL,
            outcome TEXT NOT NULL CHECK(outcome='blocked'), created_at TEXT NOT NULL
        ) WITHOUT ROWID""")
        for table, columns in (
            ("quarantine_reviews", ("id","item_id","revision","sha256","size","state",
             "evidence_sha256","policy_id","intent","blocker","snapshot_sha256","created_at")),
            ("quarantine_release_evaluations", ("id","review_id","item_id","revision",
             "blocker","outcome","created_at")),
        ):
            if tuple(row[1] for row in db.execute("PRAGMA table_info("+table+")")) != columns:
                raise RuntimeError("Invalid review schema")
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True,
        separators=(",", ":")).encode("ascii")).hexdigest()


def _snapshot(db, item, revision, policy_id):
    row = db.execute("""SELECT i.sha256,i.size,i.state,o.object_name
        FROM quarantine_items i JOIN quarantine_objects o ON o.item_id=i.id
        WHERE i.id=? AND i.revision=?""", (item, revision)).fetchone()
    if row is None:
        raise RuntimeError("Unknown or stale item")
    digest, size, state, name = row
    state = State(state)
    if state not in (State.INCONCLUSIVE, State.SUSPICIOUS, State.DETECTED, State.CLEAN):
        raise PermissionError("Item is not in a reviewable state")
    if (not isinstance(name,str) or not _ID.fullmatch(name)
            or not isinstance(digest,str) or not _DIGEST.fullmatch(digest)
            or type(size) is not int or not 0 <= size <= _MAX_REVIEW_BYTES):
        raise ValueError("Invalid review object metadata")
    history = db.execute("""SELECT previous_state,event,next_state FROM quarantine_history
        WHERE item_id=? AND revision=?""", (item, revision)).fetchone()
    if history is None or history[2] != state.value:
        raise RuntimeError("Current history missing or inconsistent")
    evidence = db.execute("""SELECT sha256,size,verdict,engine,engine_version,signatures_version,policy_id
        FROM quarantine_evidence WHERE item_id=? AND revision=?""", (item,revision)).fetchone()
    evidence_hash = "none"
    if evidence is None:
        if state != State.INCONCLUSIVE or history[1] not in (Event.SCAN_ERROR.value, Event.INVALIDATE.value):
            raise RuntimeError("Current scan evidence missing")
        blocker = Blocker.NO_CURRENT_EVIDENCE
    else:
        record = Evidence(Verdict(evidence[2]), evidence[0], evidence[1], *evidence[3:])
        # Validate identity and consistency using the recorded policy, then
        # separately determine whether it matches the current review policy.
        validate_evidence(record, sha256=digest, size=size, policy_id=record.policy_id)
        event = scan_event(record, sha256=digest, size=size, policy_id=record.policy_id)
        if history[0] != State.SCANNING.value or history[1] != event.value:
            raise RuntimeError("Evidence and history disagree")
        expected = {
            Event.SCAN_ERROR: State.INCONCLUSIVE, Event.SCAN_SUSPICIOUS: State.SUSPICIOUS,
            Event.SCAN_DETECTED: State.DETECTED, Event.SCAN_CLEAN: State.CLEAN,
        }[event]
        if state != expected:
            raise RuntimeError("Evidence and item state disagree")
        evidence_hash = _hash(list(evidence))
        blocker = {
            State.DETECTED: Blocker.DETECTED, State.SUSPICIOUS: Blocker.SUSPICIOUS,
            State.INCONCLUSIVE: Blocker.INCONCLUSIVE, State.CLEAN: Blocker.COVERAGE_UNQUALIFIED,
        }[state]
        if state == State.CLEAN and record.policy_id != policy_id:
            blocker = Blocker.POLICY_MISMATCH
    fingerprint = _hash([item, revision, digest, size, state.value, name,
                         list(history), evidence_hash, policy_id])
    return _Snapshot(item, revision, digest, size, state, name, evidence_hash, fingerprint, blocker)


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_mode, info.st_uid, info.st_nlink)


def _verified_transaction(guardian, db, directory_fd, item, revision, *,
                          action, policy_id, max_bytes, cancelled, operation):
    if (not isinstance(item,str) or not _ID.fullmatch(item)
            or type(revision) is not int or revision < 0
            or not isinstance(policy_id,str) or not 1 <= len(policy_id) <= 256
            or any(ord(c)<32 for c in policy_id)
            or type(max_bytes) is not int or not 0 <= max_bytes <= _MAX_REVIEW_BYTES):
        raise ValueError("Invalid review parameters")
    if db.in_transaction:
        raise RuntimeError("Expected idle connection")
    epoch = _authorize(guardian, (action,))

    def stop():
        return _cancelled(guardian, epoch, cancelled)

    def check():
        if stop():
            raise InterruptedError("Review cancelled")

    check()
    snapshot = _snapshot(db, item, revision, policy_id)
    if snapshot.size > max_bytes:
        raise ValueError("Review byte budget exceeded")
    before = _stamp(os.stat(snapshot.object_name, dir_fd=directory_fd, follow_symlinks=False))
    with verified_input(directory_fd, snapshot.object_name, sha256=snapshot.digest,
                        size=snapshot.size, max_bytes=max_bytes, cancelled=stop) as fd:
        def check_object():
            if (_stamp(os.fstat(fd)) != before or
                _stamp(os.stat(snapshot.object_name, dir_fd=directory_fd, follow_symlinks=False)) != before):
                raise RuntimeError("Review object changed")

        check_object()
        with guardian.authorized_publication(epoch, (action,)):
            check()
            db.execute("BEGIN IMMEDIATE")
            try:
                if _snapshot(db, item, revision, policy_id) != snapshot:
                    raise RuntimeError("Review snapshot changed")
                check_object()
                result = operation(snapshot)
                check()
                check_object()
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise


def guarded_review(guardian, db, directory_fd, item, revision, *,
                   intent, policy_id, max_bytes, cancelled):
    """Record operator intent after verifying bytes; never approve release."""
    if type(intent) is not ReviewIntent:
        raise ValueError("Explicit review intent required")

    def record(snapshot):
        review_id = uuid4().hex
        db.execute("INSERT INTO quarantine_reviews VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (review_id, item, revision, snapshot.digest, snapshot.size, snapshot.state.value,
             snapshot.evidence_hash, policy_id, intent.value, snapshot.blocker.value,
             snapshot.fingerprint, datetime.now(timezone.utc).isoformat()))
        return ReviewReceipt(review_id, item, revision, intent, snapshot.blocker)

    return _verified_transaction(guardian, db, directory_fd, item, revision,
        action=REVIEW, policy_id=policy_id, max_bytes=max_bytes, cancelled=cancelled,
        operation=record)


def guarded_evaluate_release(guardian, db, directory_fd, item, revision, *, review_id,
                             policy_id, max_bytes, cancelled):
    """Separate authorized gate. All evaluations are blocked in this revision."""
    if not isinstance(review_id,str) or not _ID.fullmatch(review_id):
        raise ValueError("Invalid review identity")

    def evaluate(snapshot):
        row = db.execute("""SELECT item_id,revision,sha256,size,state,evidence_sha256,
            policy_id,intent,blocker,snapshot_sha256 FROM quarantine_reviews WHERE id=?""",
            (review_id,)).fetchone()
        expected = (item, revision, snapshot.digest, snapshot.size, snapshot.state.value,
                    snapshot.evidence_hash, policy_id)
        if (row is None or tuple(row[:7]) != expected
                or row[8] != snapshot.blocker.value or row[9] != snapshot.fingerprint):
            raise PermissionError("Review receipt is stale or mismatched")
        intent = ReviewIntent(row[7])
        blocker = (Blocker.REVIEW_KEEP if intent is ReviewIntent.KEEP_QUARANTINED
                   else snapshot.blocker)
        evaluation_id = uuid4().hex
        db.execute("INSERT INTO quarantine_release_evaluations VALUES(?,?,?,?,?,?,?)",
            (evaluation_id, review_id, item, revision, blocker.value, "blocked",
             datetime.now(timezone.utc).isoformat()))
        return ReleaseEvaluation(evaluation_id, review_id, blocker)

    return _verified_transaction(guardian, db, directory_fd, item, revision,
        action=RELEASE, policy_id=policy_id, max_bytes=max_bytes, cancelled=cancelled,
        operation=evaluate)
