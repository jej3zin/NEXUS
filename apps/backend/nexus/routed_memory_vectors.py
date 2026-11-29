"""Versioned, provider-scoped vector cache; canonical memory remains unchanged."""
import asyncio
from contextlib import closing
import json

from nexus.advanced_memory import digest, text
from nexus.intelligence import generation
from nexus.memory_vectors import normalized, snapshot, WINDOW, PREFIX
from nexus.model_router import identity, integer
from nexus.model_router_runtime import candidates, guarded, check as check_inference

MAX_SPACES = 4


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS routed_memory_vectors (
        space TEXT NOT NULL, memory_id TEXT NOT NULL, digest TEXT NOT NULL,
        vector TEXT NOT NULL, PRIMARY KEY(space,memory_id))""")
    for name, event, table, predicate in (
        ("delete", "DELETE", "memories", ""),
        ("revise", "UPDATE OF content", "memories", ""),
        ("archive_insert", "INSERT", "memory_metadata", "WHEN NEW.layer='archived'"),
        ("archive_update", "UPDATE OF layer", "memory_metadata", "WHEN NEW.layer='archived'"),
    ):
        column = "OLD.id" if table == "memories" else "NEW.memory_id"
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS routed_vector_{name} AFTER {event}
            ON {table} {predicate} BEGIN DELETE FROM routed_memory_vectors
            WHERE memory_id={column}; END""")


async def run(g, store, catalog, provider, name, model_digest, context, confirmed, operation, write=False):
    ident = identity(name, model_digest)
    integer(context, 256, 1048576)
    if confirmed is not True:
        raise PermissionError("Explicit local embedding request required")
    with g.lock:
        epoch = g.epoch
        g.require("memory.read")
        if write:
            g.require("memory.write")
        check_inference(g, epoch, "models.embed")
    if generation.locked():
        raise RuntimeError("Local inference busy")

    def check():
        with g.lock:
            check_inference(g, epoch, "models.embed")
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
        check()
        return normalized(result)

    def space(dimensions):
        return f"{provider.provider_id}:memory:v1:{ident}:{context}:{PREFIX}:{dimensions}"

    async with generation, asyncio.timeout(180):
        await admit()
        return await operation(vector, space, check, admit)


async def rebuild(g, store, catalog, provider, name, model_digest, context, confirmed):
    async def operation(vector, space, check, admit):
        with g.lock, closing(store.connect()) as db:
            check()
            rows = snapshot(store, db)
        if not rows:
            return {"indexed": 0, "space": None, "window": WINDOW, "preserved_existing": True}
        vectors = []
        for row in rows:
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
