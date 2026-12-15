"""Advanced memory endpoints preserve the original MemoryStore contract."""
from typing import Literal
import httpx
import sqlite3
from nexus import memory_vault, memory_vectors
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool

router=APIRouter(prefix="/api/v1/advanced-memory")


class Body(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Classification(Body):
    layer: Literal["episodic","semantic","personal","operational","procedural","archived"]
    pinned: StrictBool
    review_after: str | None=None
    expected_revision: int=Field(ge=0,strict=True)
    confirmed: StrictBool


class Link(Body):
    left: UUID
    right: UUID
    relation: Literal["supports","contradicts","relates","duplicates"]
    provenance: str=Field(min_length=1,max_length=500)
    confirmed: StrictBool


def call(request,method,*args):
    try:
        return getattr(request.app.state.advanced_memory,method)(request.app.state.core.guardian,*args)
    except PermissionError:
        raise HTTPException(403,"Memory action denied")
    except KeyError:
        raise HTTPException(404,"Memory not found")
    except (ValueError,TypeError):
        raise HTTPException(422,"Invalid memory input or stale revision")


@router.get("/search")
def search(request: Request,q: str=Query(min_length=1,max_length=500),limit: int=Query(20,ge=1,le=50),include_archived: bool=False):
    return call(request,"search",q,limit,include_archived)


@router.get("/review")
def review(request: Request):
    return call(request,"review_candidates")


@router.get("/duplicates")
def duplicates(request: Request):
    return call(request,"duplicates")


@router.get("/records/{memory_id}")
def get(memory_id: UUID,request: Request):
    return call(request,"get",str(memory_id))


@router.post("/records/{memory_id}/classify")
def classify(memory_id: UUID,body: Classification,request: Request):
    return call(request,"classify",str(memory_id),body.layer,body.pinned,body.review_after,body.expected_revision,body.confirmed)


@router.post("/links",status_code=201)
def link(body: Link,request: Request):
    return call(request,"link",str(body.left),str(body.right),body.relation,body.provenance,body.confirmed)


@router.get("/graph")
def graph_overview(request: Request, q: str = Query("", max_length=500),
                   offset: int = Query(0, ge=0, le=1000000), limit: int = Query(30, ge=1, le=60)):
    return call(request, "graph_overview", q, offset, limit)


@router.get("/graph/{memory_id}/detail")
def graph_detail(memory_id: UUID, request: Request):
    return call(request, "graph_detail", str(memory_id))


@router.get("/graph/{memory_id}")
def graph(memory_id: UUID,request: Request):
    return call(request,"graph",str(memory_id))


class Confirm(Body):
    confirmed: StrictBool


class Expected(Confirm):
    expected_digest: str=Field(pattern=r"^[0-9a-f]{64}$")
    expected_revision: int=Field(ge=0,strict=True)


class Revision(Expected):
    content: str=Field(min_length=1,max_length=16000)
    note: str=Field(min_length=1,max_length=500)


class Consolidate(Expected):
    keep: UUID
    duplicate: UUID
    note: str=Field(min_length=1,max_length=500)


class Unlink(Confirm):
    left: UUID
    right: UUID
    relation: Literal["supports","contradicts","relates","duplicates"]


class Entity(Confirm):
    name: str=Field(min_length=1,max_length=100)
    provenance: str=Field(min_length=1,max_length=500)
    remove: StrictBool=False


class Model(Confirm):
    model: str=Field(min_length=1,max_length=200)
    provider: Literal["ollama","llamacpp","localai"]="ollama"
    digest: str | None=Field(default=None,min_length=64,max_length=71)
    context_tokens: int=Field(default=4096,ge=256,le=1048576,strict=True)


class Hybrid(Model):
    query: str=Field(min_length=1,max_length=500)
    limit: int=Field(default=20,ge=1,le=50,strict=True)


class VaultVersion(Confirm):
    base_digest: str=Field(pattern=r"^[0-9a-f]{64}$")


class VaultImport(VaultVersion):
    expected_note: str=Field(pattern=r"^[0-9a-f]{64}$")
    revision: int=Field(ge=0,strict=True)
    note: str=Field(min_length=1,max_length=500)


@router.post("/records/{memory_id}/revise")
def revise(memory_id: UUID,body: Revision,request: Request):
    return call(request,"change_content",str(memory_id),body.content,body.expected_digest,body.expected_revision,body.note,body.confirmed)


@router.get("/records/{memory_id}/history")
def history(memory_id: UUID,request: Request):
    return call(request,"history",str(memory_id))


@router.post("/records/{memory_id}/delete")
def delete(memory_id: UUID,body: Expected,request: Request):
    return call(request,"delete",str(memory_id),body.expected_digest,body.expected_revision,body.confirmed)


@router.post("/consolidate")
def consolidate(body: Consolidate,request: Request):
    return call(request,"consolidate",str(body.keep),str(body.duplicate),body.expected_digest,body.expected_revision,body.note,body.confirmed)


@router.post("/unlink")
def unlink(body: Unlink,request: Request):
    return call(request,"unlink",str(body.left),str(body.right),body.relation,body.confirmed)


@router.post("/records/{memory_id}/entity")
def entity(memory_id: UUID,body: Entity,request: Request):
    return call(request,"entity",str(memory_id),body.name,body.provenance,body.confirmed,body.remove)


@router.post("/index/clear")
def clear(body: Confirm,request: Request):
    return call(request,"clear_index",body.confirmed)


async def vector_call(request,function,*args):
    try:
        return await function(request.app.state.core.guardian,request.app.state.advanced_memory,*args)
    except PermissionError:
        raise HTTPException(403,"Embedding denied or revoked")
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        raise HTTPException(422,"Invalid embedding or stale index")
    except (httpx.HTTPError,OSError,RuntimeError,TimeoutError):
        raise HTTPException(503,"Local embeddings unavailable")


async def routed_vector_call(request,body,function,*args):
    from nexus.model_router_api import local_provider, model_catalog
    try:
        if body.confirmed is not True:
            raise PermissionError("Explicit local request required")
        g=request.app.state.core.guardian
        g.require("memory.read")
        g.require("models.read")
        g.require("models.embed")
        g.require("resources.read")
        if body.digest is None:
            raise ValueError("Exact reviewed model digest required")
        return await function(g,request.app.state.advanced_memory,model_catalog(request,body.provider),
                              local_provider(request,body.provider,True),body.model,body.digest,body.context_tokens,*args,body.confirmed)
    except PermissionError:
        raise HTTPException(403,"Embedding denied or revoked")
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        raise HTTPException(422,"Invalid embedding or stale index")
    except (httpx.HTTPError,OSError,RuntimeError,TimeoutError,sqlite3.Error):
        raise HTTPException(503,"Local embeddings unavailable")


@router.post("/index/rebuild")
async def rebuild(body: Model,request: Request):
    if body.digest is not None or body.provider!="ollama":
        from nexus.routed_memory_vectors import rebuild
        return await routed_vector_call(request,body,rebuild)
    return await vector_call(request,memory_vectors.rebuild,body.model,body.confirmed)


class IncrementalIndex(Model):
    dimensions: int = Field(ge=1, le=2048, strict=True)
    batch_size: int = Field(default=4, ge=1, le=8, strict=True)


@router.post("/index/refresh")
async def refresh(body: IncrementalIndex, request: Request):
    from nexus.routed_memory_vectors import refresh as incremental
    return await routed_vector_call(request, body, incremental, body.dimensions, body.batch_size)


class ChunkIndex(IncrementalIndex):
    cursor: str = Field(default="", max_length=36)


class ChunkSearch(Hybrid):
    after_id: str = Field(default="", max_length=36)
    after_part: int = Field(default=-1, ge=-1, le=15, strict=True)


@router.post("/index/chunks/refresh")
async def refresh_chunks(body: ChunkIndex, request: Request):
    from nexus.knowledge_chunk_service import refresh as incremental
    return await routed_vector_call(request, body, incremental, body.dimensions, body.cursor, body.batch_size)


@router.post("/index/chunks/search")
async def search_chunks(body: ChunkSearch, request: Request):
    from nexus.knowledge_chunk_service import search
    return await routed_vector_call(request, body, search, body.query, body.after_id, body.after_part, body.limit)


@router.post("/index/chunks/search-global")
async def search_chunks_global(body: Hybrid, request: Request):
    from nexus.knowledge_chunk_service import search_global
    return await routed_vector_call(request, body, search_global, body.query, body.limit)


class EmbeddingPreference(Body):
    provider: Literal["ollama", "llamacpp", "localai"] = "ollama"
    model: str = Field(min_length=1, max_length=200)
    digest: str = Field(min_length=64, max_length=71)
    context_tokens: int = Field(default=4096, ge=256, le=1048576, strict=True)


class EmbeddingPreferenceUpdate(Confirm):
    preference: EmbeddingPreference | None
    expected_revision: int = Field(ge=0, le=2147483646, strict=True)


@router.get("/index/preference")
def embedding_preference(request: Request):
    from nexus import knowledge_embedding_settings as settings
    try:
        return settings.read(request.app.state.advanced_memory, request.app.state.core.guardian)
    except PermissionError:
        raise HTTPException(403, "Embedding preference denied")
    except ValueError:
        raise HTTPException(422, "Invalid stored embedding preference")
    except (sqlite3.Error, OSError, RuntimeError):
        raise HTTPException(503, "Local preference unavailable")


@router.post("/index/preference")
def update_embedding_preference(body: EmbeddingPreferenceUpdate, request: Request):
    from nexus import knowledge_embedding_settings as settings
    try:
        value = body.preference.model_dump() if body.preference is not None else None
        return settings.save(request.app.state.advanced_memory, request.app.state.core.guardian,
                             value, body.expected_revision, body.confirmed)
    except PermissionError:
        raise HTTPException(403, "Embedding preference denied")
    except ValueError:
        raise HTTPException(422, "Invalid or stale embedding preference")
    except (sqlite3.Error, OSError, RuntimeError):
        raise HTTPException(503, "Local preference unavailable")


class IndexSchedule(Model):
    dimensions: int = Field(ge=1, le=2048, strict=True)
    scope: Literal["window", "chunks"] = "chunks"


class SavedIndexSchedule(Confirm):
    revision: int = Field(ge=1, le=2147483647, strict=True)
    dimensions: int = Field(ge=1, le=2048, strict=True)
    scope: Literal["window", "chunks"] = "chunks"


@router.post("/index/schedule/start-saved")
async def start_saved_index_schedule(body: SavedIndexSchedule, request: Request):
    from nexus.knowledge_index_selection import prepare
    try:
        config = prepare(request.app.state.advanced_memory, request.app.state.core.guardian,
                         body.revision, body.dimensions, body.scope, body.confirmed)
        return await request.app.state.knowledge_index_scheduler.start(config, body.confirmed)
    except PermissionError:
        raise HTTPException(403, "Saved index schedule not authorized")
    except ValueError:
        raise HTTPException(422, "Invalid or stale index selection or schedule already active")
    except (sqlite3.Error, OSError, RuntimeError):
        raise HTTPException(503, "Local preference unavailable")


@router.post("/index/schedule/start")
async def start_index_schedule(body: IndexSchedule, request: Request):
    from nexus.model_router import identity
    try:
        if body.digest is None:
            raise ValueError("Exact reviewed model digest required")
        identity(body.model, body.digest)
        return await request.app.state.knowledge_index_scheduler.start(
            body.model_dump(exclude={"confirmed"}), body.confirmed)
    except PermissionError:
        raise HTTPException(403, "Index schedule not authorized")
    except ValueError:
        raise HTTPException(422, "Invalid index schedule or schedule already active")


@router.post("/index/schedule/pause")
async def pause_index_schedule(request: Request):
    return await request.app.state.knowledge_index_scheduler.pause()


@router.get("/index/schedule")
async def index_schedule_status(request: Request):
    from nexus.intelligence import authorize
    authorize(request, "memory.read")
    return request.app.state.knowledge_index_scheduler.status()


@router.post("/hybrid")
async def hybrid(body: Hybrid,request: Request):
    if body.digest is not None or body.provider!="ollama":
        from nexus.routed_memory_vectors import hybrid
        return await routed_vector_call(request,body,hybrid,body.query,body.limit)
    return await vector_call(request,memory_vectors.hybrid,body.query,body.model,body.limit,body.confirmed)


def vault_call(request,function,*args):
    try:
        return function(request.app.state.core.guardian,request.app.state.advanced_memory,*args)
    except PermissionError:
        raise HTTPException(403,"Vault action denied")
    except (KeyError,FileNotFoundError):
        raise HTTPException(404,"Note or memory missing")
    except (ValueError,TypeError):
        raise HTTPException(422,"Invalid note or conflict")
    except OSError:
        raise HTTPException(503,"Unsafe or unavailable vault")


@router.get("/records/{memory_id}/exports")
def exports(memory_id: UUID,request: Request):
    return vault_call(request,memory_vault.exports,str(memory_id))


@router.post("/records/{memory_id}/vault/export")
def export(memory_id: UUID,body: VaultVersion,request: Request):
    return vault_call(request,memory_vault.export_note,str(memory_id),body.base_digest,body.confirmed)


@router.post("/records/{memory_id}/vault/preview")
def preview(memory_id: UUID,body: VaultVersion,request: Request):
    if body.confirmed is not True:
        raise HTTPException(403,"Explicit note read required")
    return vault_call(request,memory_vault.preview,str(memory_id),body.base_digest)


@router.post("/records/{memory_id}/vault/import")
def import_note(memory_id: UUID,body: VaultImport,request: Request):
    return vault_call(request,memory_vault.import_note,str(memory_id),body.base_digest,body.expected_note,body.revision,body.note,body.confirmed)


@router.post("/records/{memory_id}/vault/acknowledge")
def acknowledge(memory_id: UUID,body: VaultVersion,request: Request):
    return vault_call(request,memory_vault.acknowledge_removed,str(memory_id),body.base_digest,body.confirmed)


@router.post("/records/{memory_id}/used")
def mark_used(memory_id: UUID,body: Confirm,request: Request):
    return call(request,"mark_used",str(memory_id),body.confirmed)
