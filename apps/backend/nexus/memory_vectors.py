"""Bounded local embedding cache. Vectors are disposable, not canonical memory."""
import asyncio
from contextlib import closing
import json
import math
import re
from nexus.advanced_memory import digest, text
from nexus.intelligence import client, generation, local_model_info, background_busy
from nexus.resources import admit
from nexus.guardian import Decision

WINDOW=64
DIMENSIONS=2048
PREFIX=4000


def normalized(vector, dimensions=DIMENSIONS):
    if not isinstance(vector,list) or not 1<=len(vector)<=dimensions or any(type(v) not in (int,float) or abs(v)>1e100 or not math.isfinite(v) for v in vector):
        raise ValueError("Invalid embedding")
    norm=math.hypot(*vector)
    if norm==0:
        raise ValueError("Zero embedding")
    return [v/norm for v in vector]


def snapshot(store,db):
    return [dict(r) for r in db.execute("""SELECT m.id,m.content FROM memories m LEFT JOIN memory_metadata a ON a.memory_id=m.id
        WHERE coalesce(a.layer,'unclassified')!='archived' ORDER BY m.created_at DESC,m.id LIMIT ?""",(WINDOW,))]


async def response_json(c,method,path,payload=None,max_bytes=1048576):
    async with c.stream(method,path,**({"json":payload} if payload is not None else {})) as response:
        response.raise_for_status()
        raw=bytearray()
        async for chunk in response.aiter_bytes(chunk_size=4096):
            raw.extend(chunk)
            if len(raw)>max_bytes:
                raise ValueError("Provider response too large")
        return json.loads(raw)


class UnavailableModel(ValueError):
    pass


async def model_identity(c,model):
    data=await response_json(c,"GET","/api/tags")
    rows=[row for row in data["models"] if row.get("name")==model]
    if len(rows)!=1 or not isinstance(rows[0].get("digest"),str) or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}",rows[0]["digest"]):
        raise UnavailableModel("Installed model with digest required")
    if await local_model_info(c, model) is None:
        raise PermissionError("A local embedding model is required")
    return model+"@"+rows[0]["digest"]


async def embed(c,model,inputs,*,dimensions=DIMENSIONS,max_bytes=1048576):
    data=await response_json(c,"POST","/api/embed",{"model":model,"input":inputs,"truncate":False,"keep_alive":0},max_bytes=max_bytes)
    vectors=data["embeddings"]
    if not isinstance(vectors,list) or len(vectors)!=len(inputs):
        raise ValueError("Invalid embedding count")
    vectors=[normalized(v, dimensions) for v in vectors]
    if len({len(v) for v in vectors})!=1:
        raise ValueError("Incompatible dimensions")
    return vectors


async def run_bounded(g,store,model,confirmed,operation,write=False):
    text(model,200)
    if confirmed is not True:
        raise PermissionError("Explicit local model request required")
    required = ("memory.read","models.read","chat.generate") + (("memory.write",) if write else ())
    with g.lock:
        for action in required:
            g.require(action)
        epoch=g.epoch
    admit(store.path.parent)
    if background_busy(generation):
        raise ValueError("Local generation busy")

    def check():
        if (g.epoch!=epoch or g.status()["stopped"]
                or any(g.policy.evaluate(action) != Decision.ALLOW for action in required)):
            raise PermissionError("Embedding revoked")

    async def work():
        if background_busy(generation):
            raise ValueError("Local generation busy")
        async with generation:
            check()
            admit(store.path.parent)
            async with client() as c:
                identity=await model_identity(c,model)
                check()
                return await operation(c,identity,check)

    task=asyncio.create_task(work())
    try:
        async with asyncio.timeout(90):
            while not task.done():
                await asyncio.wait({task},timeout=0.1)
                check()
            check()
            return task.result()
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task,return_exceptions=True)


async def rebuild(g,store,model,confirmed):
    async def operation(c,identity,check):
        with g.lock,closing(store.connect()) as db:
            g.require("memory.read")
            rows=snapshot(store,db)
        vectors=[]
        for i in range(0,len(rows),8):
            check()
            if i and await model_identity(c,model)!=identity:
                raise ValueError("Model changed")
            with g.lock,closing(store.connect()) as db:
                check()
                if snapshot(store,db)!=rows:
                    raise ValueError("Memory changed; rebuild again")
            vectors.extend(await embed(c,model,[r["content"][:PREFIX] for r in rows[i:i+8]]))
        if len({len(v) for v in vectors})>1:
            raise ValueError("Incompatible dimensions")
        if await model_identity(c,model)!=identity:
            raise ValueError("Model changed")
        with g.lock,closing(store.connect()) as db,db:
            check()
            g.require("memory.read")
            g.require("memory.write")
            db.execute("BEGIN IMMEDIATE")
            if snapshot(store,db)!=rows:
                raise ValueError("Memory changed; rebuild again")
            db.execute("DELETE FROM memory_vectors")
            db.executemany("INSERT INTO memory_vectors VALUES (?,?,?,?)",
                [(r["id"],digest(r["content"]),identity,json.dumps(v,allow_nan=False)) for r,v in zip(rows,vectors)])
            return {"indexed":len(rows),"window":WINDOW,"prefix_chars":PREFIX,"model_identity":identity}
    return await run_bounded(g,store,model,confirmed,operation,write=True)


async def hybrid(g,store,query,model,limit,confirmed):
    text(query,500)
    if type(limit) is not int or not 1<=limit<=50:
        raise ValueError("Invalid limit")

    async def operation(c,identity,check):
        query_vector=(await embed(c,model,[query]))[0]
        if await model_identity(c,model)!=identity:
            raise ValueError("Model changed")
        with g.lock:
            check()
            g.require("memory.read")
            lexical=store.search(g,query,limit=50)
            with closing(store.connect()) as db:
                cached=db.execute("SELECT memory_id,digest,vector FROM memory_vectors WHERE model=? ORDER BY memory_id LIMIT ?",(identity,WINDOW)).fetchall()
                scores={}
                for entry in cached:
                    row=store.row(db,entry["memory_id"])
                    if row["layer"]=="archived" or row["digest"]!=entry["digest"]:
                        continue
                    vector=normalized(json.loads(entry["vector"]))
                    if len(vector)!=len(query_vector):
                        raise ValueError("Rebuild incompatible index")
                    similarity=sum(x*y for x,y in zip(vector,query_vector))
                    if similarity>0:
                        scores[row["id"]]=similarity
                semantic=sorted(scores,key=lambda i:(-scores[i],i))[:20]
                ranks={}
                for ordered in ([x["id"] for x in lexical["items"]],semantic):
                    for rank,ident in enumerate(ordered,1):
                        ranks[ident]=ranks.get(ident,0)+1/(60+rank)
                items=[dict(store.row(db,ident),fusion_score=ranks[ident],semantic_similarity=scores.get(ident))
                       for ident in sorted(ranks,key=lambda i:(-ranks[i],i))[:limit]]
            return {"items":items,"method":"reciprocal_rank_fusion","cached_candidates":len(cached),
                    "model_identity":identity,"prefix_chars":PREFIX,"semantic_window":WINDOW,
                    "lexical_window":500,"verified":False}
    return await run_bounded(g,store,model,confirmed,operation)
