from fastapi import APIRouter, HTTPException, Request, Query
from nexus.intelligence import authorize
import sqlite3
from typing import Literal
from secrets import token_hex
from nexus.guardian import Decision, STOP_EXEMPT
from pydantic import BaseModel, ConfigDict
from nexus.schema import check_schema

router = APIRouter(prefix="/api/v1/guardian")

@router.get("/status")
def status(request: Request):
    authorize(request, "guardian.read")
    return request.app.state.core.guardian.status()

@router.get("/overview")
def overview(request: Request):
    authorize(request, "guardian.read")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        stopped = guardian.status()["stopped"]
        permissions = [
            {"action": action, "decision": (
                Decision.DENY if stopped and action not in STOP_EXEMPT else guardian.policy.evaluate(action)
            ).value}
            for action in sorted(guardian.policy.allowed | guardian.policy.approval_required)
        ]
        return {"stopped": stopped, "permissions": permissions}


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

@router.get("/recovery")
def recovery(request: Request):
    authorize(request, "guardian.read")
    try:
        check_schema(request.app.state.db)
    except (OSError, sqlite3.Error, ValueError):
        return {"database_compatible": False, "stopped": request.app.state.core.guardian.status()["stopped"]}
    return {"database_compatible": True, "stopped": request.app.state.core.guardian.status()["stopped"]}


@router.post("/resume")
def resume(request: Request):
    if not recovery(request)["database_compatible"]:
        raise HTTPException(409, "Recovery requires a compatible local database")
    request.app.state.core.guardian.set_stopped(False)
    return {"stopped": False}

LocalAction = Literal["voice.capture", "voice.speak", "screen.capture", "folder.select", "camera.preview"]
_INSTANCE = token_hex(16)


class LocalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: LocalAction


def input_state(guardian, action):
    # An observation of the current policy, not a capability or authorization token.
    with guardian.lock:
        return {"allowed": not guardian.status()["stopped"] and guardian.policy.evaluate(action) == Decision.ALLOW,
                "epoch": guardian.epoch, "instance": _INSTANCE}


@router.get("/local-input/state")
def local_input_state(request: Request, action: LocalAction):
    authorize(request, "guardian.read")
    return input_state(request.app.state.core.guardian, action)


@router.post("/local-input")
def local_input(body: LocalInput, request: Request):
    # Permission check and audit only; no capability token or permission change.
    guardian = request.app.state.core.guardian
    with guardian.lock:
        epoch = guardian.epoch
        authorize(request, body.action)
        state = input_state(guardian, body.action)
        if not state["allowed"] or state["epoch"] != epoch:
            raise HTTPException(403, "Local input authorization revoked")
        return state
