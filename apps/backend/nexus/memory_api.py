from uuid import UUID
from fastapi import APIRouter, Request, HTTPException, Query
from pydantic import BaseModel, Field
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/memories")

class MemoryInput(BaseModel):
    content: str = Field(min_length=1, max_length=16000)
    source: str = Field(default="user", min_length=1, max_length=500)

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
    authorize(request, "memory.delete")
    if not request.app.state.memory.delete(str(memory_id)):
        raise HTTPException(404, "Memory not found")
    return {"deleted": True}
