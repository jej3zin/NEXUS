import sqlite3

from fastapi import APIRouter, HTTPException, Request

from nexus.evolution_review import review
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/evolution")


@router.get("/review")
def candidate_review(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "agents.read")
        authorize(request, "models.read")
        epoch = guardian.epoch
    try:
        result = review(request.app.state.agents)
        return guardian.commit_if_current(epoch, lambda: result)
    except PermissionError as error:
        raise HTTPException(403, "Review authorization revoked") from error
    except (OSError, sqlite3.Error) as error:
        raise HTTPException(503, "Local review unavailable") from error
