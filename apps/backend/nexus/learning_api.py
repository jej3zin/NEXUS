from uuid import UUID
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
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
