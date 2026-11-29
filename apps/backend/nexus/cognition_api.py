"""Authenticated local cognition endpoints. No actions or memory promotion."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from typing import Literal
import httpx
from nexus.cognition_neural import propose
from uuid import UUID
from nexus.cognition_logic import abstract
from nexus.cognition import evidence_report, simulate, estimate
from nexus.predictive_backtest import Backtest, evaluate_backtest
from nexus.creative_ideation import Ideation, worksheet

router=APIRouter(prefix="/api/v1/cognition")


class Body(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Evidence(Body):
    records: list[dict]=Field(max_length=40)


class Simulation(Body):
    nodes: list[dict]=Field(min_length=1,max_length=24)
    interventions: dict
    observations: dict=Field(default_factory=dict)
    assumptions: list[str]=Field(min_length=1,max_length=10)


class Estimate(Body):
    prior: float=Field(ge=0,le=1,strict=True)
    likelihood_true: float=Field(ge=0,le=1,strict=True)
    likelihood_false: float=Field(ge=0,le=1,strict=True)
    assumption: str=Field(min_length=1,max_length=500)


def compute(request,function,**kwargs):
    g=request.app.state.core.guardian
    try:
        with g.lock:
            g.require("cognition.analyze")
            epoch=g.epoch
        result=function(**kwargs)
        with g.lock:
            g.require("cognition.analyze")
            if epoch!=g.epoch:
                raise PermissionError("Revoked")
        return result
    except PermissionError:
        raise HTTPException(403,"Cognition denied or revoked")
    except ValueError:
        raise HTTPException(422,"Invalid cognition input")


@router.post("/evidence")
def evidence(body: Evidence,request: Request):
    return compute(request,evidence_report,records=body.records)


@router.post("/simulate")
def simulation(body: Simulation,request: Request):
    return compute(request,simulate,**body.model_dump())


@router.post("/estimate")
def estimation(body: Estimate,request: Request):
    return compute(request,estimate,**body.model_dump())


@router.post("/backtest")
def backtest(body: Backtest, request: Request):
    return compute(request, evaluate_backtest, body=body)


@router.post("/ideation")
def ideation(body: Ideation, request: Request):
    return compute(request, worksheet, body=body)


class Abstract(Body):
    concepts: list[str]=Field(min_length=1,max_length=40)
    relations: list[dict]=Field(max_length=80)
    properties: list[dict]=Field(max_length=80)
    subject: str=Field(max_length=40)
    property_name: str=Field(max_length=40)


class Confirm(Body):
    confirmed: StrictBool


class Case(Confirm):
    method: Literal["evidence","simulate","estimate","abstract"]
    payload: dict
    links: list[dict]=Field(min_length=1,max_length=5)
    note: str=Field(min_length=1,max_length=1000)


class Forecast(Confirm):
    cohort: str=Field(max_length=40)
    event: str=Field(min_length=1,max_length=500)
    probability: float=Field(ge=0,le=1,strict=True)
    assumption: str=Field(min_length=1,max_length=500)


class Outcome(Confirm):
    outcome: StrictBool
    note: str=Field(min_length=1,max_length=1000)


def stored(request,method,*args):
    try:
        return getattr(request.app.state.cognition,method)(request.app.state.core.guardian,*args)
    except PermissionError:
        raise HTTPException(403,"Cognition denied")
    except KeyError:
        raise HTTPException(404,"Unknown record")
    except ValueError:
        raise HTTPException(422,"Invalid record or unavailable source")


@router.post("/abstract")
def abstraction(body: Abstract,request: Request):
    return compute(request,abstract,**body.model_dump())


@router.get("/records")
def records(request: Request):
    return stored(request,"listing")


@router.post("/cases",status_code=201)
def save_case(body: Case,request: Request):
    return stored(request,"save",request.app.state.learning,request.app.state.research.store,
                  body.method,body.payload,body.links,body.note,body.confirmed)


@router.get("/cases/{ident}")
def get_case(ident: UUID,request: Request):
    return stored(request,"get",request.app.state.learning,request.app.state.research.store,str(ident))


@router.post("/cases/{ident}/delete")
def delete_case(ident: UUID,body: Confirm,request: Request):
    return stored(request,"delete",str(ident),body.confirmed)


@router.post("/forecasts",status_code=201)
def forecast(body: Forecast,request: Request):
    return stored(request,"forecast",body.cohort,body.event,body.probability,body.assumption,body.confirmed)


@router.post("/forecasts/{ident}/resolve")
def resolve(ident: UUID,body: Outcome,request: Request):
    return stored(request,"resolve",str(ident),body.outcome,body.note,body.confirmed)


@router.get("/scores/{cohort}")
def scores(cohort: str,request: Request):
    return stored(request,"scores",cohort)


class Neural(Confirm):
    question: str=Field(min_length=1,max_length=2000)
    model: str=Field(min_length=1,max_length=200)


@router.post("/propose")
async def neural(body: Neural,request: Request):
    try:
        if body.confirmed is not True:
            raise PermissionError("Explicit local model request required")
        return await propose(request.app.state.core.guardian,request.app.state.db,body.question,body.model)
    except PermissionError:
        raise HTTPException(403,"Cognition denied")
    except (ValueError,KeyError,TypeError,AttributeError):
        raise HTTPException(422,"Invalid model proposal")
    except (httpx.HTTPError,OSError,RuntimeError,TimeoutError):
        raise HTTPException(503,"Local model unavailable")
