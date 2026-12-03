from uuid import UUID
from fastapi import APIRouter, Request, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/memories")

class MemoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=16000)
    source: str = Field(default="user", min_length=1, max_length=500)

    @field_validator("source")
    @classmethod
    def require_declared_origin(cls, source):
        origin = source.strip().casefold()
        if origin.startswith("learning:") or origin == "nexus":
            raise ValueError("Origin reserved for internal records")
        return source


@router.post("", status_code=201)
def add(body: MemoryInput, request: Request):
    authorize(request, "memory.write")
    try:
        return request.app.state.memory.add(body.content, body.source)
    except ValueError:
        raise HTTPException(422, "Invalid memory")

@router.get("/search")
def search(request: Request, q: str = Query(min_length=1, max_length=500),
           limit: int = Query(20, ge=1, le=100), terms: bool = False):
    authorize(request, "memory.read")
    try:
        store = request.app.state.memory
        return store.search_terms(q, limit) if terms else store.search(q, limit)
    except ValueError:
        raise HTTPException(422, "Invalid query")

@router.get("/export")
def export(request: Request, limit: int = Query(100, ge=1, le=100),
           offset: int = Query(0, ge=0)):
    authorize(request, "memory.read")
    return request.app.state.memory.export(limit, offset)

@router.get("/markdown")
def markdown(request: Request, limit: int = Query(100, ge=1, le=100),
             offset: int = Query(0, ge=0)):
    authorize(request, "memory.read")
    return [{"filename": item["id"] + ".md",
             "content": "# Memory " + item["id"] + "\n\n" + item["content"]}
            for item in request.app.state.memory.export(limit, offset)]

@router.delete("/{memory_id}")
def delete(memory_id: UUID, request: Request):
    import os
    g=request.app.state.core.guardian
    with g.lock:
        authorize(request,"memory.delete")
        legacy=request.app.state.memory.path.parent / "Vault" / (str(memory_id)+".md")
        if os.path.lexists(legacy):
            raise HTTPException(409,"Remove or relocate the legacy Markdown copy before deleting the memory")
        try:
            if not request.app.state.memory.delete(str(memory_id)):
                raise HTTPException(404, "Memory not found")
        except PermissionError:
            raise HTTPException(403,"Protected memory or tracked export")
    return {"deleted": True}

@router.get("/semantic")
async def semantic(request: Request, q: str = Query(min_length=1,max_length=500),
                   model: str = Query(min_length=1,max_length=200), limit: int = Query(20,ge=1,le=100)):
    import httpx
    from nexus.semantic import semantic_search
    from nexus.memory_vectors import UnavailableModel
    try:
        return await semantic_search(request.app.state.memory, q, model, limit, request.app.state.core.guardian)
    except PermissionError as error:
        raise HTTPException(403, "Embedding access denied or revoked") from error
    except UnavailableModel as error:
        raise HTTPException(400, "Model not installed locally") from error
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RuntimeError, TimeoutError, OSError):
        raise HTTPException(503, "Local embeddings unavailable")

@router.post("/vault/export")
def vault_export(request: Request):
    g=request.app.state.core.guardian
    store = request.app.state.memory
    try:
        with g.lock:
            authorize(request,"memory.write")
            authorize(request,"memory.read")
            epoch = g.epoch
            def check():
                if g.epoch != epoch or g.status()["stopped"]:
                    raise PermissionError("Vault export revoked")
            return {"created": store.sync_markdown(store.path.parent / "Vault", check=check)}
    except PermissionError as error:
        raise HTTPException(403, "Vault export denied or revoked") from error
    except (OSError, ValueError):
        raise HTTPException(503, "Vault unavailable")
