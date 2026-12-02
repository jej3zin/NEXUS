from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ConfigDict, StrictBool
from nexus.integrations import Manifest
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
    authorize(request,"integrations.invoke")
    if not body.query.strip():
        raise HTTPException(422,"Empty query")
    try:
        return request.app.state.integrations.invoke(item,body.query,request.app.state.memory,request.app.state.core.guardian)
    except PermissionError:
        raise HTTPException(403,"Plugin unavailable")


# Same-user native clients are trusted for explicit confirmation.
# No general-purpose approval issuance is exposed to HTTP or agents.
class ExternalConfirmation(BaseModel):
    model_config=ConfigDict(extra="forbid")
    confirmed: StrictBool
    expected_authenticated: StrictBool | None = None

@router.get("/github-public/preview")
def github_preview(request: Request):
    from nexus.external_integrations import configured_transport

    authorize(request, "integrations.read")
    try:
        transport = configured_transport(request.app.state.db.parent, "github-public")
    except (OSError, ValueError) as error:
        raise HTTPException(503, "External integration configuration unavailable") from error
    return {"destination": transport.endpoint, "method": "GET", "authenticated": bool(transport.token)}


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
        if body.expected_authenticated is not None and body.expected_authenticated != bool(transport.token):
            raise HTTPException(409, "External integration changed; review the request again")
        approval=guardian.approve("network.external",transport.endpoint)
        return await transport.request(guardian,approval)
    except PermissionError:
        raise HTTPException(403,"External access denied")
    except (OSError,ValueError,httpx.HTTPError,TimeoutError):
        raise HTTPException(503,"External service unavailable")
