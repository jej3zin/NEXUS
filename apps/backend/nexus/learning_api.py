from uuid import UUID
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from nexus.intelligence import authorize
from nexus.selfdev_recovery_import import import_recovery

router = APIRouter(prefix="/api/v1/learning")

class Proposal(BaseModel):
    kind: str
    content: str = Field(min_length=1,max_length=16000)
    source: str = Field(min_length=1,max_length=500)
    confidence: float = Field(ge=0,le=1)

class Review(BaseModel):
    decision: str
    note: str = Field(min_length=1,max_length=2000)

class RecoveryImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record: str = Field(min_length=1, max_length=16384)
    expected_record_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposal_id: UUID
    candidate_session: UUID
    confirmed: StrictBool

@router.post("/proposals",status_code=201)
def propose(body: Proposal,request: Request):
    authorize(request,"learning.write")
    try:
        return request.app.state.learning.propose(**body.model_dump())
    except ValueError:
        raise HTTPException(422,"Invalid proposal")

@router.post("/proposals/import-recovery")
def import_recovery_proposal(body: RecoveryImport, request: Request):
    authorize(request,"learning.write")
    try:
        return import_recovery(request.app.state.db, request.app.state.core.guardian,
            data=body.record.encode("utf-8"), expected_record_sha256=body.expected_record_sha256,
            proposal_id=str(body.proposal_id), candidate_session=str(body.candidate_session),
            confirmed=body.confirmed)
    except PermissionError:
        raise HTTPException(403,"Recovery import denied")
    except (ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(422,"Invalid or conflicting recovery archive")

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
