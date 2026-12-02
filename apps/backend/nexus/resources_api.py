from time import monotonic
from threading import Lock
from fastapi import APIRouter, HTTPException, Request
from nexus.intelligence import authorize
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
