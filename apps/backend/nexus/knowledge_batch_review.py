"""Explicit, digest-bound review of a staged knowledge batch."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest
import json
import re

from nexus.knowledge_stage import MAX_BATCH_RECORDS, SOURCE_PREFIX

READ_ACTIONS = ("learning.read",)
REVIEW_ACTIONS = ("learning.read", "learning.review", "memory.write")


def validate_source(source):
    if not isinstance(source, str) or not re.fullmatch(
            re.escape(SOURCE_PREFIX) + r"(?:(?:txt|jsonl|json|csv|xml|sqlite):[0-9a-f]{64}|(?:txt|jsonl):[0-9a-f]{64}:p[0-9]{2})", source):
        raise ValueError("Invalid knowledge batch source")


def _pending(db, source):
    rows = db.execute(
        "SELECT id,content FROM learning_proposals WHERE kind='knowledge' AND source=? "
        "AND state='pending' ORDER BY id LIMIT ?", (source, MAX_BATCH_RECORDS + 1)).fetchall()
    if len(rows) > MAX_BATCH_RECORDS:
        raise ValueError("Knowledge batch exceeds review limit")
    return [{"id": row[0], "content": row[1],
             "digest": sha256(row[1].encode("utf-8")).hexdigest()} for row in rows]


def _digest(source, records):
    payload = [source, [[r["id"], r["digest"]] for r in records]]
    return sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def authorization_epoch(guardian, actions):
    with guardian.lock:
        for action in actions:
            guardian.require(action)
        return guardian.epoch


def review_preview(store, guardian, source):
    validate_source(source)
    epoch = authorization_epoch(guardian, READ_ACTIONS)
    with closing(store.connect()) as db:
        db.execute("PRAGMA busy_timeout=100")
        records = _pending(db, source)
    with guardian.authorized_publication(epoch, READ_ACTIONS):
        return {"source": source, "count": len(records), "digest": _digest(source, records),
                "records": records}


def approve_batch(store, guardian, source, expected_digest, note, *, confirmed, expected_epoch=None):
    if confirmed is not True:
        raise PermissionError("Explicit review confirmation required")
    validate_source(source)
    if (not isinstance(expected_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_digest)
            or not isinstance(note, str) or not note.strip() or len(note) > 2000):
        raise ValueError("Invalid knowledge review")
    epoch = authorization_epoch(guardian, REVIEW_ACTIONS)
    if expected_epoch is not None and expected_epoch != epoch:
        raise PermissionError("Review authorization revoked")
    with guardian.authorized_publication(epoch, REVIEW_ACTIONS):
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("BEGIN IMMEDIATE")
            records = _pending(db, source)
            if not records or not compare_digest(_digest(source, records), expected_digest):
                raise ValueError("Review preview changed or empty")
            reviewed_at = datetime.now(timezone.utc).isoformat()
            for record in records:
                item = record["id"]
                if db.execute("UPDATE learning_proposals SET state='approved',reviewed_at=?,review_note=? "
                              "WHERE id=? AND kind='knowledge' AND source=? AND state='pending'",
                              (reviewed_at, note, item, source)).rowcount != 1:
                    raise ValueError("Review state changed")
                db.execute("INSERT INTO memories(id,content,source,created_at) VALUES (?,?,?,?)",
                           (item, record["content"], "learning:" + item, reviewed_at))
    return {"source": source, "approved": len(records), "proposal_ids": [r["id"] for r in records]}
