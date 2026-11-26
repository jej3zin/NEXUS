
from datetime import datetime, timezone
import uuid


def run_archivist(connect_db, hybrid_search, analyze_memories, limit=5):
    """
    O Archivist encontra memórias relacionadas e gera sugestões.
    Não altera o conteúdo das memórias.
    """

    # 1. Encontrar a memória ativa mais recente
    with connect_db() as db:
        latest = db.execute("""
            SELECT * FROM memories
            WHERE status = 'active'
            ORDER BY created_at DESC
            LIMIT 1
        """).fetchone()

    if latest is None:
        return {
            "agent": "Archivist",
            "message": "Nenhuma memória ativa encontrada.",
            "suggestions": []
        }

    latest_memory = dict(latest)

    # 2. Buscar memórias candidatas
    retrieval = hybrid_search(
        latest_memory["content"][:500],
        limit=limit * 2
    )

    candidates = retrieval.get("results", [])
    suggestions = []
    analyzed = 0
    skipped = 0
    errors = []

    # 3. Comparar as candidatas
    for candidate in candidates:

        candidate_id = (
            candidate.get("id")
            or candidate.get("memory_id")
        )

        if not candidate_id or candidate_id == latest_memory["id"]:
            continue

        # Evitar reprocessar pares já registrados
        with connect_db() as db:
            existing = db.execute("""
                SELECT id, status
                FROM intelligence_suggestions
                WHERE memory_a_id = ? AND memory_b_id = ?
            """, (
                latest_memory["id"],
                candidate_id
            )).fetchone()

            row = db.execute("""
                SELECT * FROM memories
                WHERE id = ? AND status = 'active'
            """, (candidate_id,)).fetchone()

        if existing or row is None:
            skipped += 1
            continue

        if analyzed >= limit:
            break

        try:
            result = analyze_memories(
                latest_memory,
                dict(row)
            )

            analyzed += 1

            if result["kind"] == "unrelated":
                continue

            suggestion_id = str(uuid.uuid4())
            created_at = datetime.now(timezone.utc).isoformat()

            with connect_db() as db:
                db.execute("""
                    INSERT OR IGNORE INTO intelligence_suggestions
                    (id, memory_a_id, memory_b_id, kind,
                     confidence, reason, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
                """, (
                    suggestion_id,
                    latest_memory["id"],
                    candidate_id,
                    result["kind"],
                    result["confidence"],
                    result["reason"],
                    created_at
                ))

                saved = db.execute("""
                    SELECT * FROM intelligence_suggestions
                    WHERE memory_a_id = ? AND memory_b_id = ?
                """, (
                    latest_memory["id"],
                    candidate_id
                )).fetchone()

            if saved:
                suggestions.append(dict(saved))

        except Exception as error:
            errors.append({
                "memory_id": candidate_id,
                "error": str(error)
            })

    return {
        "agent": "Archivist",
        "memory_analyzed": latest_memory["id"],
        "candidates_found": len(candidates),
        "candidates_analyzed": analyzed,
        "previously_processed": skipped,
        "suggestions_created": len(suggestions),
        "suggestions": suggestions,
        "errors": errors,
        "automatically_modified_memories": False
    }
