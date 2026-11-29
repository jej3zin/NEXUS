"""Bounded loopback Ollama catalog adapter; no download, execution or remote URLs."""
import asyncio
import json
from typing import Protocol
from nexus.intelligence import client
from nexus.model_router import identity, integer

class CatalogProvider(Protocol):
    async def installed(self) -> list[dict]: ...


class OllamaCatalog:
    async def installed(self):
        async with asyncio.timeout(10):
            async with client() as c:
                async with c.stream("GET","/api/tags") as response:
                    response.raise_for_status()
                    raw=bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        raw.extend(chunk)
                        if len(raw)>1048576:
                            raise ValueError("Catalog response too large")
        rows=json.loads(raw)["models"]
        if not isinstance(rows,list) or len(rows)>100:
            raise ValueError("Catalog limit")
        result=[]
        seen=set()
        for row in rows:
            if not isinstance(row,dict):
                raise ValueError("Invalid model")
            name,digest=row.get("name"),row.get("digest")
            ident=identity(name,digest)
            if ident in seen:
                raise ValueError("Duplicate model identity")
            seen.add(ident)
            size=integer(row.get("size"),0,2**50)
            details=row.get("details") or {}
            if not isinstance(details,dict):
                raise ValueError("Invalid model details")
            result.append({"name":name,"digest":digest.removeprefix("sha256:"),"size_bytes":size,
                           "quantization_reported":str(details.get("quantization_level","unknown"))[:40],
                           "family_reported":str(details.get("family","unknown"))[:80]})
        return result
