"""Authenticated local functional self-review."""
from uuid import UUID
from typing import Literal
import httpx
from nexus.metacognition_results import compare, inspect_target, correction_status
from nexus.metacognition_neural import critique
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

router=APIRouter(prefix="/api/v1/metacognition")


class Body(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Context(Body):
    entries: list[dict]=Field(max_length=30)
    case_id: UUID | None=None


class Start(Context):
    priority: Literal["low","normal","high"]
    complexity: Literal["simple","complex"]
    risk: Literal["low","medium","high"]


class Revise(Context):
    expected_round: int=Field(ge=1,le=3,strict=True)


class Correction(Body):
    note: str=Field(min_length=1,max_length=1000)
    confirmed: StrictBool


def run(request,method,*args,body=None):
    app=request.app.state
    g=app.core.guardian
    try:
        with g.lock:
            g.require("metacognition.review")
            if body is not None:
                case=app.cognition.get(g,app.learning,app.research.store,str(body.case_id)) if body.case_id else None
                options={"case":case}
                if method=="revise":
                    options["expected_round"]=body.expected_round
                return getattr(app.metacognition,method)(g,*args,**options)
            if method in {"get","correction"}:
                ident=args[0] if method=="get" else args[1]
                case_id=app.metacognition.case_id(g,ident)
                if case_id:
                    app.cognition.get(g,app.learning,app.research.store,case_id)
            return getattr(app.metacognition,method)(g,*args)
    except PermissionError:
        raise HTTPException(403,"Review denied or revoked")
    except KeyError:
        raise HTTPException(404,"Unknown or expired review")
    except (ValueError,TypeError):
        raise HTTPException(422,"Invalid review or exhausted budget")


@router.post("/sessions",status_code=201)
def start(body: Start,request: Request):
    return run(request,"start",body.entries,body.priority,body.complexity,body.risk,body=body)


@router.get("/sessions/{ident}")
def get(ident: UUID,request: Request):
    return run(request,"get",str(ident))


@router.post("/sessions/{ident}/revise")
def revise(ident: UUID,body: Revise,request: Request):
    return run(request,"revise",str(ident),body.entries,body=body)


@router.delete("/sessions/{ident}")
def discard(ident: UUID,request: Request):
    return run(request,"discard",str(ident))


@router.post("/sessions/{ident}/correction",status_code=201)
def correction(ident: UUID,body: Correction,request: Request):
    return run(request,"correction",request.app.state.learning,str(ident),body.note,body.confirmed)


class Comparison(Body):
    baseline: str=Field(min_length=1,max_length=8000)
    candidate: str=Field(min_length=1,max_length=8000)
    criteria: list[dict]=Field(min_length=1,max_length=10)


class Critique(Body):
    objective: str=Field(min_length=1,max_length=1000)
    candidate: str=Field(min_length=1,max_length=4000)
    model: str=Field(min_length=1,max_length=200)
    confirmed: StrictBool


@router.post("/compare")
def comparison(body: Comparison,request: Request):
    g=request.app.state.core.guardian
    try:
        with g.lock:
            g.require("metacognition.review")
            return compare(**body.model_dump())
    except PermissionError:
        raise HTTPException(403,"Review denied")
    except (ValueError,TypeError):
        raise HTTPException(422,"Invalid comparison")


@router.get("/targets/{kind}/{ident}")
def target(kind: Literal["agent","project"],ident: UUID,request: Request):
    app=request.app.state
    try:
        return inspect_target(app.core.guardian,app.agents,app.projects,kind,str(ident))
    except PermissionError:
        raise HTTPException(403,"Review denied")
    except KeyError:
        raise HTTPException(404,"Unknown target")
    except (ValueError,TypeError):
        raise HTTPException(422,"Invalid target")


@router.get("/corrections/{ident}")
def status(ident: UUID,request: Request):
    app=request.app.state
    try:
        return correction_status(app.core.guardian,app.learning,str(ident))
    except PermissionError:
        raise HTTPException(403,"Review denied")
    except KeyError:
        raise HTTPException(404,"Unknown correction")


@router.post("/critique")
async def local_critique(body: Critique,request: Request):
    try:
        if body.confirmed is not True:
            raise PermissionError("Explicit local model request required")
        return await critique(request.app.state.core.guardian,request.app.state.db,
                              body.objective,body.candidate,body.model)
    except PermissionError:
        raise HTTPException(403,"Review denied or revoked")
    except (ValueError,TypeError,KeyError,AttributeError):
        raise HTTPException(422,"Invalid critique")
    except (httpx.HTTPError,OSError,RuntimeError,TimeoutError):
        raise HTTPException(503,"Local model unavailable")
