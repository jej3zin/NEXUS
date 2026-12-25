"""Bounded exact ranking of valid cached chunks in one SQLite read snapshot."""
from contextlib import closing
import json
from time import monotonic

from nexus.knowledge_chunks import (
    _digest, _limits, _vector, chunks, MAX_CHUNKS, MAX_VECTOR_BYTES, MAX_TEXT_BYTES,
    UUID_PATTERN, RANK_COLUMNS, RANK_ELIGIBLE,
)

TIMEOUT = 5.0
FETCH = 32
MAX_VECTOR_CHARS = MAX_VECTOR_BYTES  # Historical constant; limit is now measured in bytes.


def rank_global(store, key, query_vector, limit, *, cancelled=lambda: False, approved_only=False):
    dimensions = len(query_vector)
    _limits(key, dimensions)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Invalid global search limit")
    q = _vector(query_vector, dimensions)
    deadline = monotonic() + TIMEOUT

    def expired():
        return cancelled() or monotonic() >= deadline

    def check():
        if expired():
            raise TimeoutError("Global ranking interrupted; use paged search")

    top = []
    best = None
    current = None
    scanned = valid = memories = 0

    def order(item):
        return (-item["score"], item["memory_id"], item["part"])

    def retain(item):
        nonlocal memories
        if item is not None:
            memories += 1
            top.append(item)
            top.sort(key=order)
            del top[limit:]

    approved_join = ("JOIN learning_proposals p ON p.id=m.id AND p.kind='knowledge' "
                     "AND p.state='approved' AND p.reviewed_at IS NOT NULL "
                     "AND m.source='learning:'||p.id AND m.content=p.content "
                     if approved_only else "")
    with closing(store.connect()) as db:
        db.execute("PRAGMA busy_timeout=100")
        db.execute("PRAGMA query_only=ON")
        db.set_progress_handler(lambda: int(expired()), 1000)
        db.execute("BEGIN")
        check()
        rows = db.execute(
            "SELECT " + RANK_COLUMNS +
            "FROM knowledge_chunk_vectors v JOIN memories m ON m.id=v.memory_id "
            "LEFT JOIN memory_metadata a ON a.memory_id=m.id "
            + approved_join +
            "WHERE v.space=? AND " + RANK_ELIGIBLE +
            "ORDER BY v.memory_id,v.part LIMIT ?",
            (MAX_VECTOR_CHARS, MAX_TEXT_BYTES, key, UUID_PATTERN, MAX_CHUNKS+1))
        while batch := rows.fetchmany(FETCH):
            for ident, part, digest, raw, content in batch:
                check()
                scanned += 1
                if scanned > MAX_CHUNKS:
                    raise ValueError("Chunk quota exceeded; use paged search")
                if ident != current:
                    retain(best)
                    current, best = ident, None
                try:
                    if raw is None or content is None:
                        continue
                    text = chunks(content)[part]
                    if digest != _digest(content):
                        continue
                    value = _vector(json.loads(raw), dimensions)
                except (ValueError, TypeError, IndexError, OverflowError, RecursionError):
                    continue
                valid += 1
                item = {"memory_id": ident, "part": part, "text": text,
                        "score": sum(a*b for a, b in zip(q, value))}
                if approved_only:
                    item["content_digest"] = digest
                if best is None or order(item) < order(best):
                    best = item
        retain(best)
        check()
    return {"items": top, "scanned_chunks": scanned, "valid_chunks": valid,
            "matched_memories": memories, "ranking_scope": "indexed_snapshot",
            "library_complete": False, "verified": False}
