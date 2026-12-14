"""Optional chat retrieval: only active, approved knowledge, never raw memory."""
import asyncio
from contextlib import closing
from threading import Event

from nexus.knowledge_chunks import _digest, chunks
from nexus.knowledge_global_rank import rank_global
from nexus.knowledge_preference import order_candidates
from nexus.knowledge_retrieval import excerpt, reported_metadata, reviewed_text, terms_for

ACTIONS = ("memory.read", "learning.read", "models.read", "models.embed", "resources.read")
MIN_SIMILARITY = 0.55  # provisional relevance heuristic, not factual confidence


def references(store, candidates, query, limit=2):
    """Recheck canonical approved copies after the ranking snapshot."""
    result = []
    with closing(store.connect()) as db:
        db.execute("PRAGMA busy_timeout=100")
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for candidate in candidates[:8]:
            if candidate["score"] < MIN_SIMILARITY:
                continue
            row = db.execute(
                "SELECT p.id,p.content,p.source,p.reviewed_at FROM learning_proposals p "
                "JOIN memories m ON m.id=p.id AND m.source='learning:'||p.id AND m.content=p.content "
                "LEFT JOIN memory_metadata a ON a.memory_id=m.id "
                "WHERE p.id=? AND p.kind='knowledge' AND p.state='approved' "
                "AND p.reviewed_at IS NOT NULL AND coalesce(a.layer,'unclassified')!='archived'",
                (candidate["memory_id"],)).fetchone()
            if row is None:
                continue
            ident, content, source, reviewed_at = row
            if _digest(content) != candidate["content_digest"]:
                continue
            parts = chunks(content)
            part = candidate["part"]
            if not 0 <= part < len(parts):
                continue
            # Structured imports and research wrappers keep their existing
            # presentation rules. Ordinary text uses the matched chunk.
            text = (excerpt(content, source, terms_for(query))
                    if reviewed_text(content, source) != content
                    else excerpt(parts[part], source, terms_for(query)))
            result.append({"id": ident, "text": text, "source": source,
                           "reviewed_at": reviewed_at, "content_digest": candidate["content_digest"],
                           "reported_metadata": reported_metadata(content, source)})
        ordered = order_candidates(db, result)[:limit]
        for item in ordered:
            item.pop("content_digest")
        return ordered


def combine(lexical, semantic, limit=2):
    result, seen = [], set()
    for item in [*lexical, *semantic]:
        if item["id"] not in seen:
            result.append(item)
            seen.add(item["id"])
        if len(result) == limit:
            break
    return result


async def retrieve(g, store, catalog, provider, name, digest, context, query, epoch):
    from nexus.routed_memory_vectors import run
    query = query[:500].strip()
    if not query:
        return []

    async def operation(vector, space, check, admit):
        check()
        q = await vector(query)
        key = "chunks:v1:" + space(len(q))
        cancelled = Event()
        task = asyncio.create_task(asyncio.to_thread(
            rank_global, store, key, q, 8, cancelled=cancelled.is_set, approved_only=True))
        try:
            ranking = await asyncio.shield(task)
        finally:
            cancelled.set()
            await asyncio.gather(task, return_exceptions=True)
        check()
        with g.authorized_publication(epoch, ACTIONS):
            return references(store, ranking["items"], query, limit=8)

    async with asyncio.timeout(12):
        return await run(g, store, catalog, provider, name, digest, context,
                         True, operation, expected_epoch=epoch,
                         chat_preparation=True, extra_actions=("learning.read",))
