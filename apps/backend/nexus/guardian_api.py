from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from nexus.guardian import STOP_EXEMPT
from nexus.intelligence import authorize
from typing import Literal
from secrets import token_hex
from nexus.guardian import Decision
from pydantic import BaseModel, ConfigDict

router = APIRouter(prefix="/api/v1/guardian")

@router.get("/status")
def status(request: Request):
    authorize(request, "guardian.read")
    return request.app.state.core.guardian.status()

@router.get("/policy")
def policy(request: Request):
    authorize(request, "guardian.read")
    guardian = request.app.state.core.guardian
    stopped = guardian.status()["stopped"]
    rules = guardian.policy
    actions = {action: rules.evaluate(action).value for action in sorted(rules.allowed | rules.approval_required)}
    return {
        "stopped": stopped,
        "default": "deny",
        "actions": [
            {
                "action": action,
                "configured": configured,
                "effective": "deny" if stopped and action not in STOP_EXEMPT else configured,
            }
            for action, configured in actions.items()
        ],
    }


@router.get("/audit")
def audit(request: Request, limit: int = Query(100, ge=1, le=100),
          decision: Literal["allow", "deny", "approval_required", "approved"] | None = None,
          action: str | None = Query(None, min_length=1, max_length=80),
          before_id: int | None = Query(None, ge=1, le=9_223_372_036_854_775_807)):
    authorize(request, "guardian.read")
    return request.app.state.core.guardian.audit(limit, decision=decision, action=action, before_id=before_id)

@router.post("/stop")
def stop(request: Request):
    g = request.app.state.core.guardian
    try:
        g.set_stopped(True)
    except OSError as error:
        raise HTTPException(503, {
            "code": "stop_persistence_unconfirmed",
            "stopped": True,
        }) from error
    finally:
        if g.status()["stopped"]:
            request.app.state.metacognition.clear()
    return {"stopped": True}

@router.post("/resume")
def resume(request: Request):
    request.app.state.core.guardian.set_stopped(False)
    return {"stopped": False}

LocalAction = Literal["voice.capture", "voice.speak", "screen.capture", "folder.select", "camera.preview", "sensor.environment.read"]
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
