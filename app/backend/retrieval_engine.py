
import re
import sqlite3
from pathlib import Path

from vector_engine import semantic_search

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database" / "nexus.db"

RRF_K = 60


def hybrid_search(query: str, limit: int = 10):
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row

    warnings = []
    text_results = []
    vector_results = []

    # 1. Busca textual com FTS5
    terms = re.findall(r"\w+", query, flags=re.UNICODE)

    if terms:
        search_query = " AND ".join(
            f'"{term}"' for term in terms
        )

        try:
            text_results = db.execute("""
                SELECT m.id
                FROM memories_fts f
                JOIN memories m ON m.id = f.memory_id
                WHERE memories_fts MATCH ?
                  AND m.status = 'active'
                ORDER BY bm25(memories_fts)
                LIMIT ?
            """, (search_query, limit * 3)).fetchall()

        except Exception as error:
            warnings.append(f"Text search: {error}")

    # 2. Busca semântica com LanceDB
    try:
        vector_results = semantic_search(query, limit * 3)

    except Exception as error:
        warnings.append(f"Semantic search: {error}")

    # 3. Combinar rankings usando RRF
    scores = {}
    sources = {}

    for rank, row in enumerate(text_results, start=1):
        memory_id = row["id"]

        scores[memory_id] = (
            scores.get(memory_id, 0)
            + 1 / (RRF_K + rank)
        )

        sources.setdefault(memory_id, set()).add("text")

    for rank, item in enumerate(vector_results, start=1):
        memory_id = item["id"]

        scores[memory_id] = (
            scores.get(memory_id, 0)
            + 1 / (RRF_K + rank)
        )

        sources.setdefault(memory_id, set()).add("semantic")

    if not scores:
        db.close()
        return {
            "query": query,
            "results": [],
            "warnings": warnings
        }

    # 4. Recuperar dados oficiais do SQLite
    placeholders = ",".join("?" for _ in scores)

    rows = db.execute(f"""
        SELECT id, type, content, source, project, created_at
        FROM memories
        WHERE id IN ({placeholders})
          AND status = 'active'
    """, tuple(scores.keys())).fetchall()

    db.close()

    # 5. Montar resultado final
    results = []

    for row in rows:
        memory = dict(row)
        memory["score"] = scores[memory["id"]]
        memory["matched_by"] = sorted(sources[memory["id"]])
        results.append(memory)

    results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return {
        "query": query,
        "results": results[:limit],
        "warnings": warnings
    }
