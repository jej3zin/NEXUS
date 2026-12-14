"""Versioned, provider-scoped vector cache; canonical memory remains unchanged."""
import asyncio
from contextlib import closing
import json

from nexus.advanced_memory import digest, text
from nexus.intelligence import generation, background_busy
from nexus.memory_vectors import normalized, snapshot, WINDOW, PREFIX
from nexus.model_router import identity, integer
from nexus.model_router_runtime import candidates, guarded, check as check_inference

MAX_SPACES = 4


async def run(g, store, catalog, provider, name, model_digest, context, confirmed, operation, write=False, *, expected_epoch=None,
              chat_preparation=False, extra_actions=()):
    if (chat_preparation and (write or extra_actions != ("learning.read",))) or (not chat_preparation and extra_actions):
        raise ValueError("Invalid internal retrieval scope")
    ident = identity(name, model_digest)
    if provider.provider_id not in ("ollama","llamacpp","localai"):
        raise ValueError("Unknown embedding provider")
    integer(context, 256, 1048576)
    if confirmed is not True:
        raise PermissionError("Explicit local embedding request required")
    with g.lock:
        epoch = g.epoch
        if expected_epoch is not None and epoch != expected_epoch:
            raise PermissionError("Index schedule revoked")
        g.require("memory.read")
        if write:
            g.require("memory.write")
        check_inference(g, epoch, "models.embed")
        for action in extra_actions:
            g.require(action)

    def busy():
        return generation.locked() if chat_preparation else background_busy(generation)

    if busy():
        raise RuntimeError("Local inference busy")

    def check():
        with g.lock:
            check_inference(g, epoch, "models.embed")
            for action in extra_actions:
                g.require(action)
            g.require("memory.read")
            if write:
                g.require("memory.write")

    async def admit():
        check()
        live = await candidates(g, catalog, store.path.parent, provider, epoch,
                                "models.embed", "embedding", context, "balanced", ident)
        if not live:
            raise ValueError("Reviewed embedding identity unavailable")
        check()

    async def vector(value):
        await admit()
        result = await guarded(g, epoch, "models.embed", lambda: provider.embed(name, value, context))
        await admit()
        return normalized(result)

    def space(dimensions):
        return f"{provider.provider_id}:memory:v1:{ident}:{context}:{PREFIX}:{dimensions}"

    # Poll all relevant permissions (including memory scopes) while I/O is pending.
    async def work():
        if busy():
            raise RuntimeError("Local inference busy")
        async with generation:
            await admit()
            return await operation(vector, space, check, admit)
    pending = asyncio.create_task(work())
    try:
        async with asyncio.timeout(180):
            while not pending.done():
                await asyncio.wait({pending}, timeout=0.1)
                check()
            check()
            return pending.result()
    finally:
        if not pending.done():
            pending.cancel()
        await asyncio.gather(pending, return_exceptions=True)


async def rebuild(g, store, catalog, provider, name, model_digest, context, confirmed):
    async def operation(vector, space, check, admit):
        with g.lock, closing(store.connect()) as db:
            check()
            rows = snapshot(store, db)
        if not rows:
            return {"indexed": 0, "space": None, "window": WINDOW, "preserved_existing": True}
        vectors = []
        for row in rows:
            with g.lock, closing(store.connect()) as db:
                check()
                if snapshot(store, db) != rows:
                    raise ValueError("Memory changed; rebuild again")
            vectors.append(await vector(row["content"][:PREFIX]))
        dimensions = len(vectors[0])
        if any(len(v) != dimensions for v in vectors):
            raise ValueError("Embedding dimensions changed")
        key = space(dimensions)
        await admit()
        with g.lock, closing(store.connect()) as db, db:
            check()
            db.execute("BEGIN IMMEDIATE")
            if snapshot(store, db) != rows:
                raise ValueError("Memory changed; rebuild again")
            count = db.execute("SELECT count(DISTINCT space) FROM routed_memory_vectors").fetchone()[0]
            exists = db.execute("SELECT 1 FROM routed_memory_vectors WHERE space=? LIMIT 1", (key,)).fetchone()
            if not exists and count >= MAX_SPACES:
                raise ValueError("Vector space limit; clear disposable cache explicitly")
            db.execute("DELETE FROM routed_memory_vectors WHERE space=?", (key,))
            db.executemany("INSERT INTO routed_memory_vectors VALUES (?,?,?,?)",
                           [(key, row["id"], digest(row["content"]), json.dumps(v, allow_nan=False))
                            for row, v in zip(rows, vectors)])
            return {"indexed": len(rows), "space": key, "dimensions": dimensions,
                    "window": WINDOW, "preserved_existing": True}
    return await run(g, store, catalog, provider, name, model_digest, context, confirmed, operation, True)


async def hybrid(g, store, catalog, provider, name, model_digest, context, query, limit, confirmed):
    text(query, 500)
    integer(limit, 1, 50)
    async def operation(vector, space, check, admit):
        query_vector = await vector(query)
        key = space(len(query_vector))
        await admit()
        with g.lock, closing(store.connect()) as db:
            check()
            lexical = store.search(g, query, limit=50)
            cached = db.execute("""SELECT memory_id,digest,vector FROM routed_memory_vectors
                WHERE space=? ORDER BY memory_id LIMIT ?""", (key, WINDOW)).fetchall()
            scores = {}
            for entry in cached:
                row = store.row(db, entry["memory_id"])
                if row["layer"] == "archived" or row["digest"] != entry["digest"]:
                    continue
                v = normalized(json.loads(entry["vector"]))
                if len(v) != len(query_vector):
                    raise ValueError("Rebuild incompatible vector space")
                similarity = sum(x*y for x,y in zip(v, query_vector))
                if similarity > 0:
                    scores[row["id"]] = similarity
            ranks = {}
            semantic = sorted(scores, key=lambda i: (-scores[i], i))[:20]
            for ordered in ([x["id"] for x in lexical["items"]], semantic):
                for rank, ident in enumerate(ordered, 1):
                    ranks[ident] = ranks.get(ident, 0) + 1/(60+rank)
            items = [dict(store.row(db, ident), fusion_score=ranks[ident], semantic_similarity=scores.get(ident))
                     for ident in sorted(ranks, key=lambda i: (-ranks[i], i))[:limit]]
            return {"items": items, "method": "reciprocal_rank_fusion", "space": key,
                    "cached_candidates": len(cached), "semantic_window": WINDOW,
                    "lexical_window": 500, "verified": False}
    return await run(g, store, catalog, provider, name, model_digest, context, confirmed, operation)


async def refresh(g, store, catalog, provider, name, model_digest, context, dimensions, batch_size, confirmed, *, expected_epoch=None):
    from nexus.knowledge_index import refresh_window
    integer(dimensions, 1, 2048)
    integer(batch_size, 1, 8)

    async def operation(vector, space, check, admit):
        return await refresh_window(g, store, vector, space, check, admit,
                                    snapshot=snapshot, normalize=normalized,
                                    dimensions=dimensions, batch_size=batch_size,
                                    window=WINDOW, prefix=PREFIX, max_spaces=MAX_SPACES)

    return await run(g, store, catalog, provider, name, model_digest, context, confirmed, operation, True, expected_epoch=expected_epoch)
