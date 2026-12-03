"""Read-only, paginated memory graph projection."""

from collections import defaultdict
from itertools import combinations

ACTIVE = "NOT EXISTS (SELECT 1 FROM memory_metadata a WHERE a.memory_id=m.id AND a.layer='archived')"
EDGE_LIMIT = 200


def approved_sources(db, ids):
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    # Reviewed promotions use the proposal identity and review time inside the
    # same SQLite transaction. Old free-form source labels cannot establish this link.
    rows = db.execute(f"""SELECT p.id,p.confidence,p.review_note,p.reviewed_at
        FROM learning_proposals p JOIN memories m ON m.id=p.id
        WHERE p.id IN ({placeholders}) AND p.state='approved' AND m.source='learning:' || p.id
        AND p.content=m.content AND p.reviewed_at=m.created_at""", ids)
    return {row["id"]: dict(row) for row in rows}


def overview(db, query, offset, limit, *, learning_access=False):
    pattern = query.strip()
    rows = db.execute(f"""
        SELECT m.id, substr(m.content, 1, 100) AS excerpt, m.source, m.created_at,
               coalesce(a.pinned,0) AS pinned, coalesce(u.uses,0) AS uses
        FROM memories m LEFT JOIN memory_metadata a ON a.memory_id=m.id
        LEFT JOIN memory_usage u ON u.memory_id=m.id WHERE {ACTIVE}
        AND (?='' OR instr(lower(m.content),lower(?))>0 OR instr(m.created_at,?)>0 OR EXISTS (
            SELECT 1 FROM memory_entities e
            WHERE e.memory_id=m.id AND instr(lower(e.name),lower(?))>0
        ))
        ORDER BY m.created_at DESC,m.id LIMIT ? OFFSET ?
    """, (pattern, pattern, pattern, pattern, limit + 1, offset)).fetchall()
    nodes = [dict(row, pinned=bool(row["pinned"])) for row in rows[:limit]]
    ids = [node["id"] for node in nodes]
    if learning_access:
        trusted = approved_sources(db, [node["id"] for node in nodes if node["source"].startswith("learning:")])
        for node in nodes:
            if node["id"] in trusted:
                node["reviewed_origin"] = True
    edges = []
    if ids:
        keys = ",".join("?" for _ in ids)
        for row in db.execute(f"""
            SELECT left_id AS left, right_id AS right, relation AS reason
            FROM memory_links WHERE left_id IN ({keys}) AND right_id IN ({keys})
            ORDER BY left_id,right_id,relation
        """, ids + ids):
            edges.append(dict(row, kind="registered"))

        topics = defaultdict(list)
        for row in db.execute(f"""
            SELECT memory_id,name FROM memory_entities WHERE memory_id IN ({keys})
            ORDER BY name,memory_id
        """, ids):
            topics[row["name"]].append(row["memory_id"])
        seen = set()
        for name, members in topics.items():
            for left, right in combinations(members, 2):
                if (left, right) not in seen:
                    edges.append({"left": left, "right": right, "kind": "topic", "reason": name})
                    seen.add((left, right))

    return {
        "nodes": nodes,
        "edges": edges[:EDGE_LIMIT],
        "next_offset": offset + limit if len(rows) > limit else None,
        "partial_edges": len(edges) > EDGE_LIMIT,
    }


def detail(db, memory_id, *, learning_access=False):
    row = db.execute(f"""
        SELECT m.id,m.content,m.source,m.created_at,coalesce(a.pinned,0) AS pinned,
               coalesce(a.revision,0) AS revision,coalesce(a.layer,'unclassified') AS layer
        FROM memories m LEFT JOIN memory_metadata a ON a.memory_id=m.id
        WHERE m.id=? AND {ACTIVE}
    """, (memory_id,)).fetchone()
    if row is None:
        raise KeyError("Unknown active memory")
    topics = [topic[0] for topic in db.execute(
        "SELECT name FROM memory_entities WHERE memory_id=? ORDER BY name LIMIT 20", (memory_id,)
    )]
    proposal = None
    if learning_access and row["source"].startswith("learning:"):
        proposal = approved_sources(db, [memory_id]).get(memory_id)
    return dict(row, topics=topics, pinned=bool(row["pinned"]), reviewed_origin=proposal is not None,
                declared_confidence=proposal["confidence"] if proposal else None,
                review_reason=proposal["review_note"] if proposal else None,
                reviewed_at=proposal["reviewed_at"] if proposal else None)
