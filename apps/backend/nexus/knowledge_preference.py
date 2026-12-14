"""Append-only, reversible preference between reviewed lineage neighbors."""
from contextlib import closing
from datetime import datetime, timezone
from hmac import compare_digest

from nexus.knowledge_lineage import READ, WRITE, _epoch, _id, _record

DDL = (
    """CREATE TABLE IF NOT EXISTS knowledge_preference_events (
        previous_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
        choice TEXT NOT NULL CHECK(choice IN ('previous','replacement','neutral')),
        note TEXT NOT NULL, recorded_at TEXT NOT NULL,
        PRIMARY KEY(previous_id,revision))""",
)
MAX_EVENTS = 8000
MAX_CANDIDATES = 8


def _latest(db, previous_id):
    row = db.execute("SELECT revision,choice,note,recorded_at FROM knowledge_preference_events "
                     "WHERE previous_id=? ORDER BY revision DESC LIMIT 1", (previous_id,)).fetchone()
    return (dict(zip(("revision", "choice", "note", "recorded_at"), row)) if row else
            {"revision": 0, "choice": "neutral", "note": None, "recorded_at": None})


def _link(db, previous_id):
    row = db.execute("SELECT replacement_id,previous_digest,replacement_digest FROM knowledge_lineage "
                     "WHERE previous_id=?", (previous_id,)).fetchone()
    if row is None:
        raise ValueError("Reviewed lineage link required")
    return tuple(row)


def read(store, g, previous_id, *, before_revision=2147483647, limit=25):
    _id(previous_id)
    if type(before_revision) is not int or not 1 <= before_revision <= 2147483647 or type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Invalid preference history page")
    epoch = _epoch(g, READ)
    with g.authorized_publication(epoch, READ):
        with closing(store.connect()) as db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            replacement, _, _ = _link(db, previous_id)
            _record(db, previous_id, active=False)
            _record(db, replacement, active=False)
            rows = db.execute("SELECT revision,choice,note,recorded_at FROM knowledge_preference_events "
                              "WHERE previous_id=? AND revision<? ORDER BY revision DESC LIMIT ?",
                              (previous_id, before_revision, limit+1)).fetchall()
            return {"previous_id": previous_id, "replacement_id": replacement,
                    "current": _latest(db, previous_id),
                    "events": [dict(zip(("revision", "choice", "note", "recorded_at"), row)) for row in rows[:limit]],
                    "next_before_revision": rows[limit-1][0] if len(rows)>limit else None,
                    "verified": False}


def set_preference(store, g, previous_id, choice, expected_revision, note, *, confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit preference review required")
    _id(previous_id)
    if (choice not in ("previous", "replacement", "neutral") or type(expected_revision) is not int
            or not 0 <= expected_revision < 2147483646 or not isinstance(note, str) or not note.strip() or len(note)>2000):
        raise ValueError("Invalid preference review")
    epoch = _epoch(g, WRITE)
    with g.authorized_publication(epoch, WRITE):
        with closing(store.connect()) as db, db:
            db.execute("PRAGMA busy_timeout=100")
            db.execute("BEGIN IMMEDIATE")
            replacement, old_digest, new_digest = _link(db, previous_id)
            old, _ = _record(db, previous_id, active=True)
            new, _ = _record(db, replacement, active=True)
            if not (compare_digest(old["digest"], old_digest) and compare_digest(new["digest"], new_digest)):
                raise ValueError("Reviewed lineage content changed")
            current = _latest(db, previous_id)
            if current["revision"] != expected_revision or current["choice"] == choice:
                raise ValueError("Stale or unchanged preference")
            if db.execute("SELECT count(*) FROM knowledge_preference_events").fetchone()[0] >= MAX_EVENTS:
                raise ValueError("Preference history capacity reached")
            revision = expected_revision+1
            recorded = datetime.now(timezone.utc).isoformat()
            db.execute("INSERT INTO knowledge_preference_events VALUES (?,?,?,?,?)",
                       (previous_id, revision, choice, note.strip(), recorded))
    return {"previous_id": previous_id, "replacement_id": replacement, "revision": revision,
            "choice": choice, "deleted": False, "verified": False}


def order_candidates(db, candidates):
    """Stable precedence among already relevant, approved, digest-matched candidates.

    No suppression, expansion or promotion of an unmatched version. Internal
    content_digest fields are used only for validation and must not be exposed.
    """
    if len(candidates) > MAX_CANDIDATES:
        raise ValueError("Too many knowledge candidates")
    if len(candidates)<2:
        return list(candidates)
    # Standalone legacy stores may not yet contain the optional domain.
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='knowledge_preference_events'").fetchone():
        return list(candidates)
    items = {item["id"]: item for item in candidates}
    if len(items)!=len(candidates):
        raise ValueError("Duplicate knowledge candidate")
    prerequisites = {key: set() for key in items}
    for ident in items:
        edge = db.execute("SELECT replacement_id,previous_digest,replacement_digest FROM knowledge_lineage "
                          "WHERE previous_id=?", (ident,)).fetchone()
        if edge is None or edge[0] not in items:
            continue
        replacement, old_digest, new_digest = edge
        if items[ident].get("content_digest") != old_digest or items[replacement].get("content_digest") != new_digest:
            continue
        choice = _latest(db, ident)["choice"]
        if choice == "replacement":
            prerequisites[ident].add(replacement)
        elif choice == "previous":
            prerequisites[replacement].add(ident)
    remaining = list(items)
    ordered = []
    while remaining:
        ready = next((ident for ident in remaining if not prerequisites[ident].intersection(remaining)), None)
        if ready is None:
            raise ValueError("Inconsistent knowledge precedence")
        ordered.append(items[ready])
        remaining.remove(ready)
    return ordered
