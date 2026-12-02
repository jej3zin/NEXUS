from typing import Literal
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/developer")

class Record(BaseModel):
    kind: Literal["issue", "review", "release"]
    title: str = Field(min_length=1,max_length=200)
    body: str = Field(max_length=16000)

@router.get("/records")
def records(request: Request):
    authorize(request, "developer.read")
    return request.app.state.developer.list()

@router.post("/records", status_code=201)
def create(body: Record, request: Request):
    authorize(request, "developer.write")
    try:
        return {"id": request.app.state.developer.create(body.kind,body.title,body.body)}
    except ValueError:
        raise HTTPException(422,"Invalid record")

@router.get("/export")
def export(request: Request):
    authorize(request, "developer.read")
    return {"backup": request.app.state.developer.export()}

class Execution(BaseModel):
    workspace: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    task: Literal["python-tests", "git-status", "git-branches", "git-log", "git-diff"]
    confirmed: bool = Field(strict=True)
    model_config = {"extra": "forbid"}

@router.post("/execute")
def execute(body: Execution, request: Request):
    from nexus.developer_sandbox import run_task
    authorize(request, "developer.execute")
    root = request.app.state.db.parent / "workspaces"
    try:
        return run_task(root / body.workspace, root, body.task, request.app.state.core.guardian, body.confirmed, store=request.app.state.developer)
    except PermissionError:
        raise HTTPException(403, "Execution denied")
    except (OSError, ValueError, RuntimeError):
        raise HTTPException(409, "Workspace or sandbox unavailable")

class RecordChange(BaseModel):
    action: Literal["comment", "open", "request_changes", "reopen", "approve", "close"]
    note: str = Field(default="", max_length=16000)
    confirmed: bool = Field(default=False, strict=True)

@router.post("/records/{key}/change")
def change(key: str, body: RecordChange, request: Request):
    authorize(request, "developer.write")
    if body.action == "approve":
        raise HTTPException(403, "Use trusted local terminal controller for review approval")
    try:
        return request.app.state.developer.change(key, body.action, body.note, body.confirmed)
    except ValueError:
        raise HTTPException(409, "Invalid record transition")

@router.get("/records/{key}/history")
def history(key: str, request: Request):
    authorize(request, "developer.read")
    return request.app.state.developer.history(key)


@router.get("/runs")
def runs(request: Request):
    authorize(request, "developer.read")
    return request.app.state.developer.runs()


@router.get("/runs/{key}")
def run_detail(key: str, request: Request):
    authorize(request, "developer.read")
    try:
        return request.app.state.developer.run_detail(key)
    except ValueError:
        raise HTTPException(404, "Unknown run")


class NativeReview(BaseModel):
    workspace: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    base_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    head_sha: str = Field(pattern=r"^[0-9a-f]{40}$")

    model_config = {"extra": "forbid"}


@router.post("/native-review")
def native_review(body: NativeReview, request: Request):
    # This endpoint requests a real local dialog, never accepts approval from HTTP.
    from nexus.developer_native_review import request_native_review
    authorize(request, "developer.write")
    authorize(request, "developer.execute")
    try:
        return request_native_review(request.app.state.db.parent / "workspaces", body.workspace,
                                     body.base_sha, body.head_sha, request.app.state.core.guardian,
                                     request.app.state.developer)
    except PermissionError:
        raise HTTPException(403, "Native review not approved")
    except (OSError, ValueError, RuntimeError):
        raise HTTPException(409, "Native review unavailable or invalid")


class ConflictInput(BaseModel):
    workspace: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    path: str = Field(min_length=1, max_length=512)
    model_config = {"extra": "forbid"}


class ConflictResolution(ConflictInput):
    identity: str = Field(pattern=r"^[0-9a-f]{64}$")
    resolution: str = Field(max_length=16384)


@router.post("/conflict-inspect")
def conflict_inspect(body: ConflictInput, request: Request):
    from nexus.developer_conflict_editor import conflict_edit
    authorize(request, "developer.read")
    authorize(request, "developer.execute")
    try:
        return conflict_edit(request.app.state.db.parent / "workspaces", body.workspace,
                             body.path, request.app.state.core.guardian)
    except PermissionError:
        raise HTTPException(403, "Conflict inspection denied")
    except (OSError, ValueError, RuntimeError):
        raise HTTPException(409, "Unsupported or unavailable conflict")


@router.post("/conflict-resolve")
def conflict_resolve(body: ConflictResolution, request: Request):
    from nexus.developer_conflict_editor import conflict_edit
    authorize(request, "developer.write")
    authorize(request, "developer.execute")
    try:
        return conflict_edit(request.app.state.db.parent / "workspaces", body.workspace,
                             body.path, request.app.state.core.guardian,
                             expected=body.identity, resolution=body.resolution)
    except PermissionError:
        raise HTTPException(403, "Conflict resolution denied")
    except (OSError, ValueError, RuntimeError):
        raise HTTPException(409, "Conflict changed or resolution unavailable")
