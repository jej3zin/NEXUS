"""Bounded, resumable full-memory chunk cache in the canonical SQLite database."""
from contextlib import closing
from hashlib import sha256
import json
import math
from time import monotonic
from uuid import UUID

from nexus.knowledge_index import ACTIONS

CHARS = 1200
OVERLAP = 120
PAGE = 8
MAX_SPACES = 4
MAX_CHUNKS = 20_000
SCAN = 128
MAX_VECTOR_BYTES = 65536
MAX_TEXT_BYTES = 64000
UUID_PATTERN = "-".join("[0-9a-f]" * n for n in (8, 4, 4, 4, 12))
RANK_ELIGIBLE = (
    "typeof(v.memory_id)='text' AND length(CAST(v.memory_id AS BLOB))=36 AND v.memory_id GLOB ? "
    "AND typeof(v.part)='integer' AND v.part BETWEEN 0 AND 15 "
    "AND coalesce(a.layer,'unclassified')!='archived' "
)
RANK_COLUMNS = (
    "v.memory_id,v.part,v.digest,"
    "CASE WHEN typeof(v.vector)='text' AND length(CAST(v.vector AS BLOB))<=? THEN v.vector END,"
    "CASE WHEN typeof(m.content)='text' AND length(CAST(m.content AS BLOB))<=? THEN m.content END "
)
DDL = (
    """CREATE TABLE IF NOT EXISTS knowledge_chunk_vectors (
        space TEXT NOT NULL, memory_id TEXT NOT NULL, part INTEGER NOT NULL,
        digest TEXT NOT NULL, vector TEXT NOT NULL,
        PRIMARY KEY(space,memory_id,part))""",
    """CREATE TRIGGER IF NOT EXISTS knowledge_chunk_delete AFTER DELETE ON memories
        BEGIN DELETE FROM knowledge_chunk_vectors WHERE memory_id=OLD.id; END""",
    """CREATE TRIGGER IF NOT EXISTS knowledge_chunk_revise AFTER UPDATE OF content ON memories
        BEGIN DELETE FROM knowledge_chunk_vectors WHERE memory_id=OLD.id; END""",
    """CREATE TRIGGER IF NOT EXISTS knowledge_chunk_archive_insert AFTER INSERT ON memory_metadata
        WHEN NEW.layer='archived' BEGIN DELETE FROM knowledge_chunk_vectors WHERE memory_id=NEW.memory_id; END""",
    """CREATE TRIGGER IF NOT EXISTS knowledge_chunk_archive_update AFTER UPDATE OF layer ON memory_metadata
        WHEN NEW.layer='archived' BEGIN DELETE FROM knowledge_chunk_vectors WHERE memory_id=NEW.memory_id; END""",
)


def chunks(content):
    if not isinstance(content, str) or not content.strip() or len(content) > 16000:
        raise ValueError("Invalid memory text")
    parts = []
    start = 0
    while start < len(content):
        end = min(start + CHARS, len(content))
        parts.append(content[start:end])
        if end == len(content):
            break
        start = end - OVERLAP
    return parts


def _uuid(value):
    if not isinstance(value, str) or (value and str(UUID(value)) != value):
        raise ValueError("Invalid memory cursor")
    return value


def _digest(content):
    return sha256(content.encode("utf-8")).hexdigest()


def _page(db, cursor):
    return [(row[0], row[1]) for row in db.execute(
        "SELECT m.id,m.content FROM memories m LEFT JOIN memory_metadata a ON a.memory_id=m.id "
        "WHERE m.id>? AND length(CAST(m.id AS BLOB))=36 AND m.id GLOB ? "
        "AND coalesce(a.layer,'unclassified')!='archived' ORDER BY m.id LIMIT ?",
        (cursor, UUID_PATTERN, PAGE + 1))]


def _cached(db, key, ident):
    rows = db.execute("SELECT part,digest,vector FROM knowledge_chunk_vectors "
                      "WHERE space=? AND memory_id=? ORDER BY part LIMIT 17", (key, ident)).fetchall()
    if len(rows) > 16:
        raise ValueError("Invalid chunk cache")
    return {r[0]: (r[1], r[2]) for r in rows}


def _vector(value, dimensions):
    if (not isinstance(value, list) or len(value) != dimensions or
            any(type(v) not in (int, float) or not math.isfinite(v) or abs(v)>1e100 for v in value)):
        raise ValueError("Invalid chunk embedding")
    norm = math.hypot(*value)
    if not norm:
        raise ValueError("Zero chunk embedding")
    return [v/norm for v in value]


def _limits(key, dimensions):
    if not isinstance(key, str) or not key or len(key)>512:
        raise ValueError("Invalid chunk space")
    if type(dimensions) is not int or not 1<=dimensions<=2048:
        raise ValueError("Invalid dimensions")


async def refresh_page(g, store, vector, space, check, admit, *, dimensions, cursor="", batch_size=4):
    """Advance past indexed or explicitly skipped text; only canonical UUIDs are eligible."""
    key = "chunks:v1:" + space(dimensions)
    _limits(key, dimensions)
    _uuid(cursor)
    if type(batch_size) is not int or not 1<=batch_size<=8:
        raise ValueError("Invalid batch size")
    with g.lock:
        check()
        epoch = g.epoch
        with closing(store.connect()) as db:
            rows = _page(db, cursor)
            cached = {ident: _cached(db, key, ident) for ident, _ in rows[:PAGE]}
    fresh, obsolete = [], []
    last = cursor
    completed = reused = skipped = 0
    for ident, content in rows[:PAGE]:
        try:
            parts = chunks(content)
            digest = _digest(content)
        except ValueError:
            # Legacy rows remain canonical; only disposable vectors are removed.
            obsolete.extend((key, ident, part) for part in cached[ident])
            skipped += 1
            last = ident
            continue
        valid = set()
        for part, entry in cached[ident].items():
            try:
                if not 0 <= part < len(parts) or entry[0] != digest:
                    raise ValueError("Stale chunk")
                _vector(json.loads(entry[1]), dimensions)
                valid.add(part)
            except (ValueError, TypeError, OverflowError):
                obsolete.append((key, ident, part))
        reused += len(valid)
        for part, text in enumerate(parts):
            if part in valid:
                continue
            if len(fresh) >= batch_size:
                break
            check()
            value = _vector(await vector(text), dimensions)
            fresh.append((key, ident, part, digest, json.dumps(value, allow_nan=False)))
            valid.add(part)
        if len(valid) != len(parts):
            break
        last = ident
        completed += 1
    await admit()
    check()
    with g.authorized_publication(epoch, ACTIONS):
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("BEGIN IMMEDIATE")
            if _page(db, cursor) != rows or any(_cached(db, key, i) != c for i,c in cached.items()):
                raise ValueError("Memory or cache changed; retry page")
            if fresh:
                exists = db.execute("SELECT 1 FROM knowledge_chunk_vectors WHERE space=? LIMIT 1", (key,)).fetchone()
                if not exists and db.execute("SELECT count(DISTINCT space) FROM knowledge_chunk_vectors").fetchone()[0]>=MAX_SPACES:
                    raise ValueError("Chunk space quota reached")
                count = db.execute("SELECT count(*) FROM knowledge_chunk_vectors WHERE space=?", (key,)).fetchone()[0]
                if count-len(obsolete)+len(fresh)>MAX_CHUNKS:
                    raise ValueError("Chunk quota reached")
            db.executemany("DELETE FROM knowledge_chunk_vectors WHERE space=? AND memory_id=? AND part=?", obsolete)
            db.executemany("INSERT INTO knowledge_chunk_vectors VALUES (?,?,?,?,?)", fresh)
    done = completed + skipped == len(rows) and len(rows)<=PAGE
    return {"space": key, "processed": len(fresh), "reused": reused,
            "completed_memories": completed, "skipped_memories": skipped,
            "next_cursor": None if done else last,
            "done": done, "chunk_chars": CHARS, "overlap_chars": OVERLAP}


def rank_page(db, key, query_vector, *, after_id="", after_part=-1, limit=10):
    """Rank a bounded cache page, not the entire corpus. No canonical writes."""
    dimensions = len(query_vector)
    _limits(key, dimensions)
    _uuid(after_id)
    if type(after_part) is not int or not -1<=after_part<=15 or type(limit) is not int or not 1<=limit<=50:
        raise ValueError("Invalid search page")
    q = _vector(query_vector, dimensions)
    deadline = monotonic() + 1
    rows = db.execute("SELECT " + RANK_COLUMNS + "FROM knowledge_chunk_vectors v "
                      "JOIN memories m ON m.id=v.memory_id LEFT JOIN memory_metadata a ON a.memory_id=m.id "
                      "WHERE v.space=? AND (v.memory_id,v.part)>(?,?) AND " + RANK_ELIGIBLE +
                      "ORDER BY v.memory_id,v.part LIMIT ?",
                      (MAX_VECTOR_BYTES, MAX_TEXT_BYTES, key, after_id, after_part, UUID_PATTERN, SCAN+1)).fetchall()
    scores = []
    for ident, part, digest, raw, content in rows[:SCAN]:
        if monotonic()>deadline:
            raise TimeoutError("Chunk ranking timed out")
        try:
            if raw is None or content is None:
                continue
            text = chunks(content)[part]
            if digest != _digest(content):
                continue
            value = _vector(json.loads(raw), dimensions)
        except (ValueError, TypeError, IndexError, OverflowError, RecursionError):
            continue
        scores.append({"memory_id": ident, "part": part, "text": text,
                       "score": sum(a*b for a,b in zip(q,value))})
    next_cursor = list(rows[SCAN-1][:2]) if len(rows)>SCAN else None
    return {"items": sorted(scores, key=lambda r:(-r["score"],r["memory_id"],r["part"]))[:limit],
            "next_cursor": next_cursor, "partial": next_cursor is not None}
