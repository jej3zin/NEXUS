from threading import Lock
from time import monotonic
from fastapi import APIRouter, HTTPException, Request
from nexus.intelligence import authorize
from nexus.linux_diagnostics import inventory
from nexus.resources import snapshot, gpu_snapshot

router = APIRouter(prefix="/api/v1/resources")

_gpu_lock = Lock()
_gpu_expires = 0.0
_gpu_devices = []


def recent_gpu_devices():
    global _gpu_expires, _gpu_devices
    with _gpu_lock:
        if monotonic() >= _gpu_expires:
            _gpu_devices = gpu_snapshot()
            _gpu_expires = monotonic() + 5
        return _gpu_devices


@router.get("/status")
def status(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "resources.read")
        epoch = guardian.epoch
    result = dict(snapshot(request.app.state.db.parent), gpu=recent_gpu_devices())
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Resource read revoked")
    return result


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
