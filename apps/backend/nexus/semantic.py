import math
from nexus.intelligence import client

async def semantic_search(store, query, model, limit):
    items = store.export(100,active_only=True)
    if not items:
        return []
    async with client() as c:
        response = await c.post("/api/embed", json={"model": model, "input": [query] + [i["content"] for i in items], "truncate": False, "keep_alive": 0})
        response.raise_for_status()
        vectors = response.json()["embeddings"]
    if len(vectors) != len(items) + 1:
        raise ValueError("Invalid embeddings")
    def normalize(v):
        if not isinstance(v, list) or not v or len(v) > 16384 or not all(isinstance(x, (int,float)) and math.isfinite(x) for x in v):
            raise ValueError("Invalid vector")
        norm = math.hypot(*v)
        if not norm:
            raise ValueError("Zero vector")
        return [x/norm for x in v]
    q = normalize(vectors[0])
    ranked = []
    for item, vector in zip(items, vectors[1:]):
        v = normalize(vector)
        if len(v) != len(q):
            raise ValueError("Incompatible dimensions")
        ranked.append((sum(a*b for a,b in zip(q,v)), item))
    return [dict(item, score=score) for score,item in sorted(ranked,key=lambda x:x[0],reverse=True)[:limit]]
