"""Advanced memory endpoints preserve the original MemoryStore contract."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool

router=APIRouter(prefix="/api/v1/advanced-memory")


class Body(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Classification(Body):
    layer: Literal["episodic","semantic","personal","operational","procedural","archived"]
    pinned: StrictBool
    review_after: str | None=None
    expected_revision: int=Field(ge=0,strict=True)
    confirmed: StrictBool


class Link(Body):
    left: UUID
    right: UUID
    relation: Literal["supports","contradicts","relates","duplicates"]
    provenance: str=Field(min_length=1,max_length=500)
    confirmed: StrictBool


def call(request,method,*args):
    try:
        return getattr(request.app.state.advanced_memory,method)(request.app.state.core.guardian,*args)
    except PermissionError:
        raise HTTPException(403,"Memory action denied")
    except KeyError:
        raise HTTPException(404,"Memory not found")
    except (ValueError,TypeError):
        raise HTTPException(422,"Invalid memory input or stale revision")


@router.get("/search")
def search(request: Request,q: str=Query(min_length=1,max_length=500),limit: int=Query(20,ge=1,le=50),include_archived: bool=False):
    return call(request,"search",q,limit,include_archived)


@router.get("/review")
def review(request: Request):
    return call(request,"review_candidates")


@router.get("/duplicates")
def duplicates(request: Request):
    return call(request,"duplicates")


@router.get("/records/{memory_id}")
def get(memory_id: UUID,request: Request):
    return call(request,"get",str(memory_id))


@router.post("/records/{memory_id}/classify")
def classify(memory_id: UUID,body: Classification,request: Request):
    return call(request,"classify",str(memory_id),body.layer,body.pinned,body.review_after,body.expected_revision,body.confirmed)


@router.post("/links",status_code=201)
def link(body: Link,request: Request):
    return call(request,"link",str(body.left),str(body.right),body.relation,body.provenance,body.confirmed)


@router.get("/graph/{memory_id}")
def graph(memory_id: UUID,request: Request):
    return call(request,"graph",str(memory_id))
