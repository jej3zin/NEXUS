from fastapi import APIRouter, HTTPException, Request, Query
from nexus.intelligence import authorize
from typing import Literal
from pydantic import BaseModel, ConfigDict

router = APIRouter(prefix="/api/v1/guardian")

@router.get("/status")
def status(request: Request):
    authorize(request, "guardian.read")
    return request.app.state.core.guardian.status()

@router.get("/audit")
def audit(request: Request, limit: int = Query(100, ge=1, le=100)):
    authorize(request, "guardian.read")
    return request.app.state.core.guardian.audit(limit)

@router.post("/stop")
def stop(request: Request):
    g = request.app.state.core.guardian
    try:
        g.set_stopped(True)
    except OSError as error:
        raise HTTPException(503, "Guardian stopped in memory; could not persist stop") from error
    finally:
        if g.status()["stopped"]:
            request.app.state.metacognition.clear()
    return {"stopped": True}

@router.post("/resume")
def resume(request: Request):
    request.app.state.core.guardian.set_stopped(False)
    return {"stopped": False}

class LocalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["voice.capture", "voice.speak", "screen.capture", "folder.select"]


@router.post("/local-input")
def local_input(body: LocalInput, request: Request):
    # Permission check and audit only; no capability token or permission change.
    authorize(request, body.action)
    return {"allowed": True}
