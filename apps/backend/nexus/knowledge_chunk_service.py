"""Route chunk indexing and paged search through the reviewed local model path."""
from contextlib import closing

from nexus.knowledge_chunks import refresh_page, rank_page

READ_ACTIONS = ("memory.read", "models.read", "models.embed", "resources.read")


async def _route(*args, **kwargs):
    from nexus.routed_memory_vectors import run
    return await run(*args, **kwargs)


async def refresh(g, store, catalog, provider, name, model_digest, context,
                  dimensions, cursor, batch_size, confirmed, *, expected_epoch=None):
    async def operation(vector, space, check, admit):
        return await refresh_page(g, store, vector, space, check, admit,
                                  dimensions=dimensions, cursor=cursor, batch_size=batch_size)

    return await _route(g, store, catalog, provider, name, model_digest, context,
                        confirmed, operation, True, expected_epoch=expected_epoch)


async def search(g, store, catalog, provider, name, model_digest, context,
                 query, after_id, after_part, limit, confirmed):
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        raise ValueError("Invalid search query")

    async def operation(vector, space, check, admit):
        with g.lock:
            check()
            epoch = g.epoch
        query_vector = await vector(query)
        key = "chunks:v1:" + space(len(query_vector))
        await admit()
        check()
        with g.authorized_publication(epoch, READ_ACTIONS):
            with closing(store.connect()) as db:
                db.execute("PRAGMA busy_timeout=100")
                result = rank_page(db, key, query_vector, after_id=after_id,
                                   after_part=after_part, limit=limit)
        return {**result, "space": key, "ranking_scope": "page", "verified": False}

    return await _route(g, store, catalog, provider, name, model_digest, context,
                        confirmed, operation)
