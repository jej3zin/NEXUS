"""Research routes; same-user authenticated native clients only."""
from uuid import UUID
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/research")


class Capture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(min_length=1, max_length=100)
    repo: str = Field(min_length=1, max_length=100)
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    filename: str = Field(min_length=1, max_length=120)
    confirmed: StrictBool


class Knowledge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=14000)


@router.post("/evidence", status_code=201)
async def capture(body: Capture, request: Request):
    authorize(request, "research.capture")
    try:
        return await request.app.state.research.capture(request.app.state.core.guardian, **body.model_dump())
    except PermissionError:
        raise HTTPException(403, "Research denied or revoked")
    except ValueError:
        raise HTTPException(422, "Invalid source, response or research limit")
    except (httpx.HTTPError, OSError, TimeoutError):
        raise HTTPException(503, "Research source unavailable")


@router.get("/evidence")
def list_evidence(request: Request):
    authorize(request, "research.read")
    return request.app.state.research.store.list()


@router.get("/evidence/{item}")
def get_evidence(item: UUID, request: Request):
    authorize(request, "research.read")
    value = request.app.state.research.store.get(str(item))
    if value is None:
        raise HTTPException(404, "Unknown evidence")
    return value


@router.delete("/evidence/{item}")
def delete_evidence(item: UUID, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "research.delete")
        if not request.app.state.research.store.delete(str(item)):
            raise HTTPException(404, "Unknown evidence")
    return {"deleted": True}


@router.post("/evidence/{item}/propose", status_code=201)
def propose(item: UUID, body: Knowledge, request: Request):
    try:
        return request.app.state.research.propose(request.app.state.core.guardian,
                                                  request.app.state.learning, str(item), body.summary)
    except PermissionError:
        raise HTTPException(403, "Proposal denied")
    except KeyError:
        raise HTTPException(404, "Unknown evidence")
    except ValueError:
        raise HTTPException(422, "Invalid proposal")
