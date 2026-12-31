"""Local authenticated project management routes."""
import sqlite3
from typing import Literal
import httpx
from nexus.project_planning import preview
from nexus.cognition_store import planner_context
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from nexus.resources import admit
from nexus.autonomy_preview import Approval, AutonomyPreview, Restore, append_revision, read_revision, review_proposal
from nexus.intelligence import authorize

router=APIRouter(prefix="/api/v1/projects")


class Body(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Task(Body):
    key: str=Field(min_length=1,max_length=40)
    title: str=Field(min_length=1,max_length=200)
    acceptance: str=Field(min_length=1,max_length=500)
    depends_on: list[str]=Field(max_length=30)
    kind: Literal["manual","skill","agent"]
    arguments: dict


class Create(Body):
    objective: str=Field(min_length=1,max_length=2000)
    tasks: list[Task]=Field(min_length=1,max_length=30)
    plan: dict | None = None


class Confirm(Body):
    confirmed: StrictBool


class Control(Confirm):
    expected_checkpoint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class Retry(Confirm):
    expected_checkpoint: str = Field(pattern=r"^[0-9a-f]{64}$")


class Accept(Confirm):
    note: str=Field(min_length=1,max_length=1000)


def call(request,method,*args):
    try:
        return getattr(request.app.state.projects,method)(request.app.state.core.guardian,*args)
    except PermissionError:
        raise HTTPException(403,"Project action denied")
    except KeyError:
        raise HTTPException(404,"Unknown project or task")
    except ValueError:
        raise HTTPException(409,"Invalid graph, state or execution budget")
    except (RuntimeError,OSError):
        raise HTTPException(503,"Local execution unavailable")


@router.get("")
def listing(request: Request):
    return call(request,"list")


@router.post("/autonomy-preview")
def autonomy_preview(body: AutonomyPreview, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "projects.read")
        return review_proposal(body)


@router.get("/autonomy-review")
def current_autonomy_review(request: Request):
    with request.app.state.core.guardian.lock:
        authorize(request, "projects.read")
        try:
            return read_revision(request.app.state.db)
        except sqlite3.Error as error:
            raise HTTPException(503, "Review history unavailable") from error


@router.post("/autonomy-review")
def record_autonomy_review(body: Approval | Restore, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "projects.propose")
        try:
            return append_revision(request.app.state.db, body)
        except PermissionError as error:
            raise HTTPException(403, "Review requires confirmation") from error
        except ValueError as error:
            raise HTTPException(409, "Review budget or revision rejected") from error
        except sqlite3.Error as error:
            raise HTTPException(503, "Review history unavailable") from error


@router.post("",status_code=201)
def create(body: Create,request: Request):
    return call(request,"create",body.objective,[t.model_dump() for t in body.tasks],body.plan,request.app.state.learning)


@router.get("/{project}")
def get(project: UUID,request: Request):
    return call(request,"get",str(project))


@router.get("/{project}/delegations")
def delegations(project: UUID, request: Request):
    try:
        return call(request, "delegation_evidence", str(project))
    except sqlite3.Error:
        raise HTTPException(503, "Delegation history unavailable")


@router.get("/{project}/audit")
def audit(project: UUID,request: Request):
    return call(request,"audit",str(project))


@router.post("/{project}/control/{action}")
def control(project: UUID,action: Literal["approve","pause","resume","cancel"],body: Control,request: Request):
    return call(request,"transition",str(project),action,body.confirmed,request.app.state.skills,body.expected_checkpoint,request.app.state.agents)


@router.post("/{project}/tasks/{key}/run")
def run(project: UUID,key: str,body: Confirm,request: Request):
    return call(request,"run",request.app.state.skills,str(project),key,body.confirmed,admit,request.app.state.agents)


@router.post("/{project}/tasks/{key}/accept")
def accept(project: UUID,key: str,body: Accept,request: Request):
    return call(request,"finish",str(project),key,body.note,body.confirmed)


@router.post("/{project}/tasks/{key}/retry")
def retry(project: UUID,key: str,body: Retry,request: Request):
    return call(request,"reconcile",str(project),key,body.confirmed,body.expected_checkpoint,request.app.state.skills,request.app.state.agents)


class Batch(Confirm):
    keys: list[str]=Field(min_length=1,max_length=3)
    expected_checkpoint: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


@router.post("/{project}/batch")
def batch(project: UUID,body: Batch,request: Request):
    return call(request,"batch",request.app.state.skills,request.app.state.agents,str(project),body.keys,body.confirmed,admit,body.expected_checkpoint)


class Preview(Confirm):
    objective: str=Field(min_length=1,max_length=2000)
    model: str | None=Field(default=None,min_length=1,max_length=200)
    provider: Literal["ollama","llamacpp","localai"]="ollama"
    feedback_id: UUID | None=None
    cognition_case_id: UUID | None=None


@router.post("/preview")
async def propose_preview(body: Preview,request: Request):
    try:
        if body.confirmed is not True:
            raise PermissionError("Explicit model request required")
        g=request.app.state.core.guardian
        controls = request.app.state.agents.controls
        ticket = controls.ticket("planner")

        def check_availability():
            if controls.ticket("planner") != ticket:
                raise PermissionError("Planner availability changed")

        feedback=""
        if body.feedback_id:
            g.require("learning.read")
            source=request.app.state.learning.get(str(body.feedback_id))
            if not source or source["state"]!="approved":
                raise ValueError("Approved feedback required")
            feedback=source["content"][:2000]
        context=None
        if body.cognition_case_id:
            case=request.app.state.cognition.get(g,request.app.state.learning,request.app.state.research.store,str(body.cognition_case_id))
            context=planner_context(case)
        options={}
        if body.provider!="ollama" and body.model is not None:
            raise ValueError("Alternate provider requires reviewed selection")
        if body.model is None:
            from nexus.model_router_api import model_catalog, local_provider
            g.require("models.read")
            g.require("resources.read")
            options={"model_catalog":model_catalog(request,body.provider)}
            if body.provider!="ollama":
                options["provider"]=local_provider(request,body.provider,True)
        result=await preview(g,request.app.state.skills,request.app.state.db,body.objective,body.model,feedback,context,availability=check_availability,**options)
        check_availability()
        if context:
            risk="Cognição condicional não verificada; revisar caso "+context["case_id"]
            if context.get("conflicting_claims") or context.get("abstained"):
                risk+=" — conflito ou abstenção exige revisão."
            result["plan"]["risks"]=[risk]+result["plan"]["risks"][:4]
        return result
    except PermissionError:
        raise HTTPException(403,"Planning denied")
    except (ValueError,KeyError,TypeError,AttributeError):
        raise HTTPException(422,"Invalid preview")
    except (httpx.HTTPError,OSError,RuntimeError,TimeoutError):
        raise HTTPException(503,"Local planning unavailable")
