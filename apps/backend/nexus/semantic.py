"""Direct local semantic search over the existing bounded active-memory window."""
from nexus.memory_vectors import embed, model_identity, run_bounded


async def semantic_search(store, query, model, limit, guardian):
    async def rank(provider, identity, check):
        items = store.export(100, active_only=True)
        if not items:
            return []
        texts = [query, *(item["content"] for item in items)]
        vectors = []
        for offset in range(0, len(texts), 4):
            check()
            if offset and await model_identity(provider, model) != identity:
                raise ValueError("Embedding model changed")
            check()
            if store.export(100, active_only=True) != items:
                raise ValueError("Active memory changed during search")
            vectors.extend(await embed(provider, model, texts[offset:offset + 4],
                                       dimensions=16384, max_bytes=4 * 1024 * 1024))
        query_vector = vectors[0]
        if any(len(vector) != len(query_vector) for vector in vectors):
            raise ValueError("Incompatible embedding dimensions")
        if await model_identity(provider, model) != identity:
            raise ValueError("Embedding model changed")
        with guardian.lock:
            check()
            guardian.require("memory.read")
            if store.export(100, active_only=True) != items:
                raise ValueError("Active memory changed during search")
            scored = [dict(item, score=sum(x*y for x, y in zip(query_vector, vector)))
                      for item, vector in zip(items, vectors[1:])]
            return sorted(scored, key=lambda item: item["score"], reverse=True)[:limit]

    return await run_bounded(guardian, store, model, True, rank)
