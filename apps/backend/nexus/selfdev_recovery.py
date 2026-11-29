"""Check review history in a trusted backup without restoring the live ledger."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3

from nexus.self_development import CHECKS, FINAL, _digest, _path, _sha, _text
from nexus.selfdev_backup import ACTION, MAX_BYTES, _validate


def inspect_history(guardian, data, expected_digest):
    """Check consistency, not authenticity, of a maintenance snapshot."""
    guardian.require(ACTION)
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Invalid snapshot size")
    if sha256(data).hexdigest() != expected_digest:
        raise ValueError("Snapshot digest mismatch")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        counts = _validate(db)
        expected = {"selfdev_proposals": ["id", "payload", "digest", "state"],
                    "selfdev_events": ["id", "proposal_id", "timestamp", "event", "details"]}
        for table, columns in expected.items():
            if [row[1] for row in db.execute(f"PRAGMA table_info({table})")] != columns:
                raise ValueError("Unexpected ledger schema")
        # Iterate once in proposal/event order instead of repeated table scans.
        seen = 0
        rows = db.execute("""SELECT p.id,p.payload,p.digest,p.state,e.event,e.details
            FROM selfdev_proposals p LEFT JOIN selfdev_events e ON p.id=e.proposal_id
            ORDER BY p.id,e.id""")
        current = None
        history = []
        for pid, payload, digest, state, event, details in rows:
            if current is None or current[0] != pid:
                if current is not None:
                    _check_history(current, history)
                guardian.require(ACTION)
                current = (pid, payload, digest, state)
                history = []
            if event is not None:
                history.append((event, details))
                seen += 1
                if len(history) > 2:
                    raise ValueError("Unexpected review history")
        if current is not None:
            _check_history(current, history)
        if seen != counts["selfdev_events"]:
            raise ValueError("Orphan or duplicate event")
    guardian.require(ACTION)
    return {"sha256": expected_digest, "counts": counts, "history_consistent": True,
            "origin_authenticated": False, "live_database_changed": False}


def _check_history(record, history):
    _, raw, digest, state = record
    payload = json.loads(raw)
    if not isinstance(payload, dict) or set(payload) != {
        "objective", "rationale", "risk", "base_sha", "candidate_sha", "paths", "provenance"
    } or _digest(payload) != digest:
        raise ValueError("Invalid proposal payload or digest")
    for key, limit in (("objective", 500), ("rationale", 2000), ("provenance", 2000)):
        _text(payload[key], limit)
    base, candidate = _sha(payload["base_sha"]), _sha(payload["candidate_sha"])
    paths = payload["paths"]
    if (base == candidate or len(base) != len(candidate) or payload["risk"] not in ("low", "medium", "high")
            or not isinstance(paths, list) or not 1 <= len(paths) <= 20):
        raise ValueError("Invalid proposal fields")
    if sorted(set(_path(path) for path in paths)) != paths:
        raise ValueError("Invalid proposal paths")
    if not history or history[0][0] != "submitted" or json.loads(history[0][1]) != {"digest": digest}:
        raise ValueError("Missing or invalid submission event")
    if state == "pending" and len(history) == 1:
        return
    if state not in FINAL or len(history) != 2 or history[1][0] != state:
        raise ValueError("Inconsistent review state")
    details = json.loads(history[1][1])
    if not isinstance(details, dict) or set(details) != {"reviewer", "notes", "digest", "candidate_sha", "evidence"}:
        raise ValueError("Invalid review event")
    if details["digest"] != digest or details["candidate_sha"] != candidate:
        raise ValueError("Review candidate mismatch")
    _text(details["reviewer"], 120)
    _text(details["notes"], 2000)
    evidence = details["evidence"]
    if state != "reviewed":
        if evidence is not None:
            raise ValueError("Unexpected review evidence")
        return
    if not isinstance(evidence, dict) or set(evidence) != CHECKS:
        raise ValueError("Missing review evidence")
    for item in evidence.values():
        if (not isinstance(item, dict) or set(item) != {"passed", "sha256"}
                or item["passed"] is not True or len(_sha(item["sha256"])) != 64):
            raise ValueError("Invalid review evidence")
