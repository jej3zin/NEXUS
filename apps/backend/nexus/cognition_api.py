"""Authenticated local cognition endpoints. No actions or memory promotion."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from nexus.cognition import evidence_report, simulate, estimate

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
