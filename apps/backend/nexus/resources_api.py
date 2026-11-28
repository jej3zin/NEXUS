from fastapi import APIRouter, Request
from nexus.intelligence import authorize
from nexus.resources import snapshot, gpu_snapshot

router = APIRouter(prefix="/api/v1/resources")

@router.get("/status")
def status(request: Request):
    authorize(request,"resources.read")
    return dict(snapshot(request.app.state.db.parent),gpu=gpu_snapshot())
