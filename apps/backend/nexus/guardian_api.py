from fastapi import APIRouter, Request, Query
from nexus.intelligence import authorize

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
    with g.lock:
        g.set_stopped(True)
        request.app.state.metacognition.clear()
    return {"stopped": True}

@router.post("/resume")
def resume(request: Request):
    request.app.state.core.guardian.set_stopped(False)
    return {"stopped": False}
