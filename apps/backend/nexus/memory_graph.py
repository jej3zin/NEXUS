"""Read-only, paginated memory graph projection."""

from collections import defaultdict
from itertools import combinations

ACTIVE = "NOT EXISTS (SELECT 1 FROM memory_metadata a WHERE a.memory_id=m.id AND a.layer='archived')"
EDGE_LIMIT = 200


def overview(db, query, offset, limit):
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


def detail(db, memory_id):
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
    confidence = None
    if row["source"].startswith("learning:"):
        proposal = db.execute(
            "SELECT confidence FROM learning_proposals WHERE id=? AND state='approved'",
            (row["source"][len("learning:"):],)
        ).fetchone()
        if proposal is not None:
            confidence = proposal["confidence"]
    return dict(row, topics=topics, pinned=bool(row["pinned"]), declared_confidence=confidence)
