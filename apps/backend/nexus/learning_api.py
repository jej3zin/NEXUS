from uuid import UUID
from fastapi import APIRouter, Request, HTTPException, Query
import sqlite3
from pydantic import BaseModel, Field, ConfigDict, StrictBool
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/learning")

class Proposal(BaseModel):
    kind: str
    content: str = Field(min_length=1,max_length=16000)
    source: str = Field(min_length=1,max_length=500)
    confidence: float = Field(ge=0,le=1)

class Review(BaseModel):
    decision: str
    note: str = Field(min_length=1,max_length=2000)

@router.post("/proposals",status_code=201)
def propose(body: Proposal,request: Request):
    authorize(request,"learning.write")
    try:
        return request.app.state.learning.propose(**body.model_dump())
    except ValueError:
        raise HTTPException(422,"Invalid proposal")

@router.get("/proposals")
def proposals(request: Request):
    authorize(request,"learning.read")
    authorize(request,"memory.read")
    store = request.app.state.learning
    return [dict(item, related=store.related(item["content"]) if item["state"]=="pending" else []) for item in store.list()]

@router.post("/proposals/{item}/review")
def review(item: UUID,body: Review,request: Request):
    authorize(request,"learning.review")
    if body.decision == "approved":
        authorize(request,"memory.write")
    try:
        return request.app.state.learning.review(str(item),body.decision,body.note)
    except ValueError:
        raise HTTPException(409,"Invalid review or proposal not pending")


@router.get("/knowledge/review-plan")
def knowledge_review_plan(request: Request, offset: int = Query(0, ge=0, le=100000),
                          limit: int = Query(25, ge=1, le=50)):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "learning.read")
        authorize(request, "memory.read")
        epoch = guardian.epoch
    try:
        result = request.app.state.learning.knowledge_review_plan(offset=offset, limit=limit)
    except sqlite3.Error:
        raise HTTPException(503, "Knowledge review temporarily unavailable")
    try:
        with guardian.authorized_publication(epoch, ("learning.read", "memory.read")):
            return result
    except PermissionError:
        raise HTTPException(403, "Knowledge review revoked")


@router.get("/knowledge/import-review")
def imported_knowledge_review(request: Request, limit: int = Query(25, ge=1, le=50)):
    from nexus.knowledge_import_review import ACTIONS, audit
    guardian = request.app.state.core.guardian
    with guardian.lock:
        for action in ACTIONS:
            authorize(request, action)
        epoch = guardian.epoch
    try:
        result = audit(request.app.state.learning, limit=limit)
        with guardian.authorized_publication(epoch, ACTIONS):
            return result
    except PermissionError:
        raise HTTPException(403, "Import review revoked")
    except ValueError:
        raise HTTPException(422, "Import review exceeds supported snapshot or invalid input")
    except (sqlite3.Error, TimeoutError, OSError, RuntimeError):
        raise HTTPException(503, "Import review temporarily unavailable")


class ReviewScheduleStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool


@router.post("/knowledge/schedule/start")
def start_knowledge_schedule(body: ReviewScheduleStart, request: Request):
    try:
        return request.app.state.knowledge_scheduler.start(body.confirmed)
    except PermissionError:
        raise HTTPException(403, "Knowledge schedule denied")


@router.post("/knowledge/schedule/pause")
def pause_knowledge_schedule(request: Request):
    return request.app.state.knowledge_scheduler.pause()


@router.get("/knowledge/schedule")
def knowledge_schedule_status(request: Request):
    authorize(request, "learning.read")
    authorize(request, "memory.read")
    return request.app.state.knowledge_scheduler.status()
