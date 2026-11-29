from fastapi import APIRouter, HTTPException, Request
from nexus.intelligence import authorize
from nexus.linux_diagnostics import inventory
from nexus.resources import snapshot, gpu_snapshot

router = APIRouter(prefix="/api/v1/resources")

@router.get("/status")
def status(request: Request):
    authorize(request,"resources.read")
    return dict(snapshot(request.app.state.db.parent),gpu=gpu_snapshot())


@router.get("/linux-diagnostics")
def linux_diagnostics(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "linux.diagnostics.read")
        epoch = guardian.epoch

    try:
        result = inventory(request.app.state.db.parent)
    except NotImplementedError as error:
        raise HTTPException(501, "Linux diagnostics require Linux") from error
    except OSError as error:
        raise HTTPException(503, "Linux diagnostics unavailable") from error

    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Diagnostics revoked")
    return result


@router.get("/database-check")
def database_check(request: Request):
    from nexus.maintenance_check import quick_check

    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "resources.read")
        epoch = guardian.epoch

    result = quick_check(request.app.state.db)
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Database check revoked")
    return {"status": result}
