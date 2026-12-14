"""Reviewed links between immutable approved imports; no retrieval suppression."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest
import re
from uuid import UUID

from nexus.knowledge_import_reference import reference

DDL = (
    """CREATE TABLE IF NOT EXISTS knowledge_lineage (
        previous_id TEXT PRIMARY KEY, replacement_id TEXT NOT NULL UNIQUE,
        previous_digest TEXT NOT NULL, replacement_digest TEXT NOT NULL,
        note TEXT NOT NULL, recorded_at TEXT NOT NULL,
        CHECK(previous_id!=replacement_id))""",
)
READ = ("learning.read", "memory.read")
WRITE = (*READ, "learning.review", "memory.write")
MAX_LINKS = 2000


def _id(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Invalid knowledge identifier")
    return value


def _epoch(g, actions):
    with g.lock:
        for action in actions:
            g.require(action)
        return g.epoch


def _record(db, ident, *, active):
    row = db.execute(
        "SELECT p.id,p.content,p.source,p.reviewed_at,coalesce(a.layer,'unclassified') "
        "FROM learning_proposals p JOIN memories m ON m.id=p.id "
        "AND m.source='learning:'||p.id AND m.content=p.content "
        "LEFT JOIN memory_metadata a ON a.memory_id=m.id "
        "WHERE p.id=? AND p.kind='knowledge' AND p.state='approved' AND p.reviewed_at IS NOT NULL",
        (ident,)).fetchone()
    if row is None or (active and row[4] == "archived"):
        raise ValueError("Approved canonical knowledge unavailable")
    parsed = reference(row[1], row[2])
    if parsed is None or not parsed[1].get("reported_record_id"):
        raise ValueError("Structured import identifier required")
    return {"id": row[0], "content": row[1], "source": row[2], "reviewed_at": row[3],
            "layer": row[4], "digest": sha256(row[1].encode("utf-8")).hexdigest(),
            "reported_metadata": parsed[1]}, parsed[0]


def _edge(row):
    return None if row is None else dict(zip(("previous_id", "replacement_id", "previous_digest",
                                             "replacement_digest", "note", "recorded_at"), row))


def history(store, g, ident):
    _id(ident)
    epoch = _epoch(g, READ)
    with g.authorized_publication(epoch, READ):
        with closing(store.connect()) as db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            record, _ = _record(db, ident, active=False)
            previous = _edge(db.execute("SELECT * FROM knowledge_lineage WHERE replacement_id=?", (ident,)).fetchone())
            following = _edge(db.execute("SELECT * FROM knowledge_lineage WHERE previous_id=?", (ident,)).fetchone())
            return {"record": record, "previous": previous, "replacement": following,
                    "retrieval_changed": False, "verified": False}


def link(store, g, previous_id, replacement_id, previous_digest, replacement_digest, note, *, confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit lineage review required")
    _id(previous_id)
    _id(replacement_id)
    if (previous_id == replacement_id or any(not isinstance(d, str) or not re.fullmatch(r"[0-9a-f]{64}", d)
                                            for d in (previous_digest, replacement_digest))
            or not isinstance(note, str) or not note.strip() or len(note) > 2000):
        raise ValueError("Invalid lineage review")
    epoch = _epoch(g, WRITE)
    with g.authorized_publication(epoch, WRITE):
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("BEGIN IMMEDIATE")
            previous, old_text = _record(db, previous_id, active=True)
            replacement, new_text = _record(db, replacement_id, active=True)
            if not (compare_digest(previous["digest"], previous_digest)
                    and compare_digest(replacement["digest"], replacement_digest)):
                raise ValueError("Knowledge changed since review")
            if (previous["reported_metadata"]["reported_record_id"] != replacement["reported_metadata"]["reported_record_id"]
                    or old_text == new_text):
                raise ValueError("Distinct projections of the same declared identifier required")
            # Append only to a terminal record, with a previously unlinked successor.
            # This excludes forks, joins, cycles and ambiguous chain merges.
            if db.execute("SELECT 1 FROM knowledge_lineage WHERE previous_id IN (?,?) OR replacement_id=?",
                          (previous_id, replacement_id, replacement_id)).fetchone():
                raise ValueError("Lineage already linked or not terminal")
            if db.execute("SELECT count(*) FROM knowledge_lineage").fetchone()[0] >= MAX_LINKS:
                raise ValueError("Lineage capacity reached")
            recorded_at = datetime.now(timezone.utc).isoformat()
            edge = (previous_id, replacement_id, previous_digest, replacement_digest, note.strip(), recorded_at)
            db.execute("INSERT INTO knowledge_lineage VALUES (?,?,?,?,?,?)", edge)
    return {"link": _edge(edge), "retrieval_changed": False, "deleted": False, "verified": False}
