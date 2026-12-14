from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ConfigDict, StrictBool
from nexus.integrations import Manifest, PluginBusy
from nexus.intelligence import authorize

router=APIRouter(prefix="/api/v1/integrations")

class Toggle(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled: StrictBool

class Invocation(BaseModel):
    model_config=ConfigDict(extra="forbid")
    query: str=Field(min_length=1,max_length=200)

@router.get("")
def list_plugins(request: Request):
    authorize(request,"integrations.read")
    return request.app.state.integrations.list()

@router.post("",status_code=201)
def register(request: Request, manifest: Manifest):
    authorize(request,"integrations.write")
    try:
        request.app.state.integrations.register(manifest)
    except ValueError:
        raise HTTPException(409,"Invalid or duplicate manifest")
    return manifest

@router.post("/{item}/toggle")
def toggle(request: Request,item: str,body: Toggle):
    authorize(request,"integrations.write")
    try:
        request.app.state.integrations.toggle(item,body.enabled)
    except KeyError:
        raise HTTPException(404,"Unknown plugin")
    except PermissionError:
        raise HTTPException(403,"Plugin unavailable")
    return {"enabled":body.enabled}

@router.post("/{item}/invoke")
def invoke(request: Request,item: str,body: Invocation):
    if not body.query.strip():
        raise HTTPException(422,"Empty query")
    try:
        return request.app.state.integrations.invoke(item,body.query,request.app.state.memory,request.app.state.core.guardian)
    except PermissionError:
        raise HTTPException(403,"Plugin unavailable")
    except PluginBusy:
        raise HTTPException(429,"Plugin already running")
    except ValueError:
        raise HTTPException(422,"Invalid plugin query")


# Same-user native clients are trusted for explicit confirmation.
# No general-purpose approval issuance is exposed to HTTP or agents.
class ExternalConfirmation(BaseModel):
    model_config=ConfigDict(extra="forbid")
    confirmed: StrictBool

@router.post("/github-public/read")
async def github_public(request: Request,body: ExternalConfirmation):
    import httpx
    from nexus.external_integrations import configured_transport
    authorize(request,"integrations.invoke")
    if not body.confirmed:
        raise HTTPException(403,"Confirmation required")
    guardian=request.app.state.core.guardian
    try:
        transport=configured_transport(request.app.state.db.parent,"github-public")
        approval=guardian.approve("network.external",transport.endpoint, consumer="integration.github")
        return await transport.request(guardian,approval, consumer="integration.github")
    except PermissionError:
        raise HTTPException(403,"External access denied")
    except (OSError,ValueError,httpx.HTTPError,TimeoutError):
        raise HTTPException(503,"External service unavailable")


from nexus.technology_registry import (
    TechnologyReview, reviewed_inventory,
    record_review, review_history
)
import sqlite3


@router.get("/technologies")
def technology_catalog(request: Request):
    authorize(request, "integrations.read")

    try:
        result = reviewed_inventory(request.app.state.db)
    except (OSError, ValueError, sqlite3.Error):
        raise HTTPException(503, "Technology inventory unavailable")

    authorize(request, "integrations.read")
    return result


@router.post("/technologies/review", status_code=201)
def technology_review(request: Request, body: TechnologyReview):
    authorize(request, "integrations.write")

    try:
        return record_review(
            request.app.state.db,
            request.app.state.core.guardian,
            body
        )
    except PermissionError:
        raise HTTPException(403, "Review denied")
    except ValueError:
        raise HTTPException(409, "Review invalid or changed")
    except sqlite3.Error:
        raise HTTPException(503, "Review unavailable")


@router.get("/technologies/{technology}/history")
def technology_history(
    technology: str, request: Request, before: int | None = None
):
    import re

    authorize(request, "integrations.read")

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", technology):
        raise HTTPException(422, "Invalid technology")

    if before is not None and before < 1:
        raise HTTPException(422, "Invalid cursor")

    try:
        result = review_history(
            request.app.state.db, technology, before
        )
    except sqlite3.Error:
        raise HTTPException(503, "History unavailable")

    authorize(request, "integrations.read")
    return result
