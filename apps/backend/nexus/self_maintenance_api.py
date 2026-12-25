"""HTTP surface for bounded Foundation self-maintenance (v1.0.1 core)."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from nexus.intelligence import authorize
from nexus.self_maintenance import build_preview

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
    """Destructive cleanup remains disabled pending security validation."""
    raise HTTPException(503, "Cleanup temporarily disabled for security validation")
