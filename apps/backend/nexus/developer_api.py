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
