"""HTTP surface for bounded Foundation self-maintenance (v1.0.1 core)."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.intelligence import authorize
from nexus.resources_api import snapshot_operation
from nexus.self_maintenance import apply_cleanup, build_preview

router = APIRouter(prefix="/api/v1/maintenance/cleanup")


class ApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool


@router.post("/preview")
def preview_cleanup(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "maintenance.cleanup.preview")
        epoch = guardian.epoch
    root = request.app.state.db.parent
    try:
        result = build_preview(
            root,
            epoch=epoch,
            instance=request.app.state.maintenance_instance,
        )
    except (OSError, PermissionError, ValueError) as error:
        raise HTTPException(503, "Cleanup preview unavailable") from error
    with guardian.lock:
        if guardian.epoch != epoch or guardian.status()["stopped"]:
            raise HTTPException(403, "Cleanup preview revoked")
        authorize(request, "maintenance.cleanup.preview")
    return result


@router.post("/apply")
def apply_cleanup_route(request: Request, body: ApplyRequest):
    if not body.confirmed:
        raise HTTPException(403, "Explicit cleanup confirmation required")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "maintenance.cleanup.apply")
        epoch = guardian.epoch

    root = request.app.state.db.parent
    with snapshot_operation(root) as directory_fd:
        try:
            with guardian.authorized_publication(epoch, ("maintenance.cleanup.apply",)):
                if guardian.status()["stopped"] or guardian.epoch != epoch:
                    raise PermissionError("Cleanup revoked")
                result = apply_cleanup(
                    root,
                    revision=body.revision,
                    epoch=epoch,
                    instance=request.app.state.maintenance_instance,
                    directory_fd=directory_fd,
                    cancelled=lambda: guardian.epoch != epoch or guardian.status()["stopped"],
                )
        except PermissionError as error:
            raise HTTPException(403, "Cleanup denied or revoked") from error
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        except OSError as error:
            raise HTTPException(503, "Cleanup operation unavailable") from error
    return result
