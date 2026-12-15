"""Stage bounded knowledge batches in the existing learning review queue."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest
import json
from uuid import uuid4

from nexus import knowledge_ingest

MAX_BATCH_RECORDS = 100
SOURCE_PREFIX = "knowledge-import:v1:"
ACTIONS = ("learning.read", "learning.write")


class ImportCancelled(Exception):
    pass


def manifest(kind, data):
    records = knowledge_ingest.preview(kind, data)
    if len(records) > MAX_BATCH_RECORDS or any(not r.content.strip() for r in records):
        raise ValueError("Batch exceeds staging limits or contains blank records")
    file_digest = sha256(data).hexdigest()
    payload = {"kind": kind, "file_digest": file_digest,
               "records": [r.digest for r in records]}
    digest = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"digest": digest, "file_digest": file_digest, "count": len(records)}, records


def stage(store, guardian, kind, data, expected_digest, *, confirmed, cancelled=lambda: False, expected_epoch=None):
    """Atomically stage pending proposals, never write approved knowledge.

    Duplicate content is skipped only within the same file and format. Distinct
    source files retain separate provenance. A rejected proposal is not reopened.
    The existing learning review flow controls promotion to active memory.
    """
    if confirmed is not True or not isinstance(expected_digest, str):
        raise PermissionError("Explicit import confirmation required")
    if len(expected_digest) != 64 or any(c not in "0123456789abcdef" for c in expected_digest):
        raise ValueError("Invalid preview digest")
    with guardian.lock:
        for action in ACTIONS:
            guardian.require(action)
        epoch = guardian.epoch
        if expected_epoch is not None and expected_epoch != epoch:
            raise PermissionError("Import authorization revoked")
    if cancelled():
        raise ImportCancelled()
    meta, records = manifest(kind, data)
    if not compare_digest(meta["digest"], expected_digest):
        raise ValueError("Import preview changed")
    source = SOURCE_PREFIX + kind + ":" + meta["file_digest"]
    return publish_records(store, guardian, epoch, source, meta, [r.content for r in records], cancelled)


def publish_records(store, guardian, epoch, source, meta, contents, cancelled):
    """Internal shared transaction, called only after server-side preview validation."""
    if not 1 <= len(contents) <= MAX_BATCH_RECORDS:
        raise ValueError("Invalid batch size")
    created, skipped = [], 0
    with guardian.authorized_publication(epoch, ACTIONS):
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT content FROM learning_proposals WHERE kind='knowledge' AND source=? LIMIT ?",
                (source, MAX_BATCH_RECORDS + 1)).fetchall()
            if len(existing) > MAX_BATCH_RECORDS:
                raise ValueError("Existing import exceeds batch limit")
            seen = {row[0] for row in existing}
            for content in contents:
                if cancelled():
                    raise ImportCancelled()
                if content in seen:
                    skipped += 1
                    continue
                item = str(uuid4())
                db.execute("INSERT INTO learning_proposals VALUES (?,?,?,?,?,'pending',?,NULL,NULL)",
                           (item, "knowledge", content, source, 0.0,
                            datetime.now(timezone.utc).isoformat()))
                seen.add(content)
                created.append(item)
            if cancelled():
                raise ImportCancelled()
    return {**meta, "source": source, "created": len(created), "skipped": skipped,
            "proposal_ids": created, "state": "pending_review"}
