from time import monotonic
from threading import Lock
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.intelligence import authorize
from nexus.linux_diagnostics import inventory
from nexus.resources import MAX_RESERVE_MIB, MIN_RESERVE_MIB, gpu_snapshot, reserve_mib, set_reserve_mib, snapshot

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
    root = request.app.state.db.parent
    result = snapshot(root)
    try:
        reserve = reserve_mib(root)
    except OSError:
        reserve = None
    result = dict(result, gpu=recent_gpu_devices(), reserve_mib=reserve)
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Resource read revoked")
    return result


class ResourceReservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool
    reserve_mib: int = Field(strict=True, ge=MIN_RESERVE_MIB, le=MAX_RESERVE_MIB)


@router.put("/reservation")
def reservation(body: ResourceReservation, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit confirmation required")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "resources.configure")
        epoch = guardian.epoch
        root = request.app.state.db.parent
        try:
            ram = snapshot(root)["ram"]
            if ram is None or body.reserve_mib * 1024**2 > ram["total"]:
                raise HTTPException(422, "Reservation exceeds measurable memory")
            guardian.commit_if_current(epoch, lambda: set_reserve_mib(root, body.reserve_mib))
        except PermissionError as error:
            raise HTTPException(403, "Resource reservation revoked") from error
        except OSError as error:
            raise HTTPException(503, "Resource reservation unavailable") from error
    return {"reserve_mib": body.reserve_mib}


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
