from datetime import datetime, timedelta, timezone
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field, StrictBool, ConfigDict
from nexus.guardian import Decision
from nexus.intelligence import authorize
from nexus.resources import admit

def check_resources(request):
    try:
        admit(request.app.state.db.parent)
    except (RuntimeError, OSError):
        raise HTTPException(503,"Insufficient local resources")

router = APIRouter(prefix="/api/v1/agents")

class TaskInput(BaseModel):
    agent: str
    goal: str = Field(min_length=1,max_length=4000)

@router.post("/tasks",status_code=201)
def submit(body: TaskInput, request: Request):
    authorize(request,"agents.write")
    try:
        return request.app.state.agents.submit(body.agent,body.goal)
    except PermissionError:
        raise HTTPException(409,"Agent or area disabled")
    except ValueError:
        raise HTTPException(422,"Invalid task or queue full")

class TaskControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool


class TaskSchedule(TaskControl):
    priority: int = Field(strict=True, ge=0, le=3)
    scheduled_at: datetime | None


@router.put("/tasks/{task}/schedule")
def schedule(task: UUID, body: TaskSchedule, request: Request):
    if not body.confirmed:
        raise HTTPException(403, "Explicit confirmation required")
    scheduled = body.scheduled_at
    if scheduled is not None:
        now = datetime.now(timezone.utc)
        if scheduled.tzinfo is None or not now < scheduled <= now + timedelta(days=365):
            raise HTTPException(422, "Schedule must be within the next year and include a time zone")
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "agents.write")
        if scheduled is not None:
            authorize(request, "agents.run")
        epoch = guardian.epoch
        try:
            result = guardian.commit_if_current(epoch, lambda: request.app.state.agents.set_schedule(
                str(task), body.priority, scheduled.astimezone(timezone.utc).isoformat() if scheduled else None,
            ))
        except PermissionError as error:
            raise HTTPException(403, "Task schedule revoked") from error
    if result is None:
        raise HTTPException(409, "Task schedule is no longer editable")
    return result


@router.post("/tasks/{task}/pause")
def pause(task: UUID, body: TaskControl, request: Request):
    if body.confirmed is not True:
        raise HTTPException(403, "Explicit confirmation required")
    with request.app.state.core.guardian.lock:
        authorize(request, "agents.cancel")
        store=request.app.state.agents
        if not store.pause(str(task)):
            raise HTTPException(409, "Task not pausable")
        return store.get(str(task))


@router.post("/tasks/{task}/resume")
def resume(task: UUID, body: TaskControl, request: Request):
    if body.confirmed is not True:
        raise HTTPException(403, "Explicit confirmation required")
    with request.app.state.core.guardian.lock:
        authorize(request, "agents.write")
        store=request.app.state.agents
        if not store.resume(str(task)):
            raise HTTPException(409, "Task not resumable or specialist disabled")
        return store.get(str(task))


@router.get("/history/{agent}")
def history(agent: str, request: Request):
    authorize(request, "agents.read")
    try:
        return request.app.state.agents.history(agent)
    except ValueError:
        raise HTTPException(404, "Unknown specialist")


@router.get("/tasks")
def tasks(request: Request):
    authorize(request,"agents.read")
    return request.app.state.agents.list()

@router.post("/tasks/{task}/run")
def run(task: UUID, request: Request):
    authorize(request,"agents.run")
    check_resources(request)
    try:
        return request.app.state.agents.run(str(task),request.app.state.core.guardian)
    except ValueError:
        raise HTTPException(409,"Task not queued")
    except PermissionError:
        raise HTTPException(403,"Forbidden")

@router.post("/tasks/{task}/cancel")
def cancel(task: UUID, request: Request):
    authorize(request,"agents.cancel")
    if not request.app.state.agents.cancel(str(task)):
        raise HTTPException(409,"Task not cancellable")
    return {"cancelled":True}

from nexus.agent_planning import execute
import httpx

class ConsultationTurn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    user: str=Field(min_length=1,max_length=1000)
    assistant: str=Field(min_length=1,max_length=1000)


class PlanInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    model: str = Field(min_length=1,max_length=200)
    conversation: StrictBool=False
    history: list[ConsultationTurn]=Field(default_factory=list,max_length=3)
    confirmed: StrictBool=False

@router.post("/tasks/{task}/plan")
async def plan(task: UUID, body: PlanInput, request: Request):
    authorize(request,"agents.run")
    check_resources(request)
    if body.conversation and not body.confirmed:
        raise HTTPException(403,"Explicit consultation required")
    if body.conversation:
        authorize(request,"agents.read")
    try:
        return await execute(request.app.state.agents, request.app.state.memory,
                             request.app.state.core.guardian, str(task), body.model, request.app.state.skills, request.app.state.advanced_memory,
                             conversation=body.conversation,history=[t.model_dump() for t in body.history])
    except PermissionError:
        raise HTTPException(403,"Forbidden or stopped")
    except ValueError:
        raise HTTPException(409,"Task or model unavailable")
    except (httpx.HTTPError, TimeoutError, KeyError, TypeError):
        raise HTTPException(503,"Local planning failed")


class AvailabilityInput(BaseModel):
    kind: str
    name: str
    enabled: bool = Field(strict=True)

class ProfileInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    confirmed: StrictBool
    expected_revision: int=Field(ge=0,strict=True)
    profile: dict


class ComparisonInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    baseline: str=Field(min_length=1,max_length=200)
    candidate: str=Field(min_length=1,max_length=200)
    suite: Literal["specialist-exact-v1","specialist-exact-v2","specialist-exact-v3"]="specialist-exact-v1"
    confirmed: StrictBool


@router.post("/evaluations/{agent}")
async def evaluate_specialist(agent: str, body: ComparisonInput, request: Request):
    if body.confirmed is not True:
        raise HTTPException(403,"Explicit evaluation required")
    authorize(request,"agents.run")
    check_resources(request)
    from nexus.specialist_benchmark import compare
    try:
        return await compare(request.app.state.agents,request.app.state.core.guardian,agent,body.baseline,body.candidate,suite=body.suite)
    except PermissionError:
        raise HTTPException(403,"Evaluation denied or revoked")
    except ValueError:
        raise HTTPException(409,"Invalid model selection or generation busy")
    except (httpx.HTTPError,TimeoutError,KeyError,TypeError,AttributeError,OSError):
        raise HTTPException(503,"Local comparison failed")


@router.get("/evidence/{agent}")
def evidence(agent: str, request: Request):
    authorize(request,"agents.read")
    try:
        with request.app.state.core.guardian.lock:
            from nexus.specialist_evaluation import history
            result=request.app.state.agents.execution_evidence(agent)
            result["comparisons"]=history(request.app.state.agents,agent)
            return result
    except ValueError:
        raise HTTPException(404,"Unknown specialist")


@router.get("/profiles/{agent}")
def read_profile(agent: str, request: Request):
    authorize(request,"agents.read")
    guardian=request.app.state.core.guardian
    controls=request.app.state.agents.controls
    try:
        with guardian.lock:
            result=controls.profile(agent)
            required={"memory_search":("memory.read",),"research_plan":("research.read",),
                      "skill_list":("skills.read",),"skill_run":("skills.run",)}
            result["guardian_allowed"]=[tool for tool,actions in required.items()
                if all(guardian.policy.evaluate(action)==Decision.ALLOW for action in ("agents.run",*actions))]
            result["history"]=controls.profile_history(agent)
            return result
    except ValueError:
        raise HTTPException(404,"Unknown specialist")


@router.put("/profiles/{agent}")
def write_profile(agent: str, body: ProfileInput, request: Request):
    if body.confirmed is not True:
        raise HTTPException(403,"Explicit confirmation required")
    with request.app.state.core.guardian.lock:
        authorize(request,"agents.read")
        authorize(request,"agents.write")
        try:
            request.app.state.agents.controls.configure(agent,body.profile,body.expected_revision)
            return read_profile(agent,request)
        except ValueError:
            raise HTTPException(409,"Invalid or stale specialist profile")


@router.get("/collaboration-activity")
def collaboration_activity(request: Request):
    authorize(request,"projects.read")
    try:
        return request.app.state.projects.collaboration_activity(request.app.state.core.guardian)
    except PermissionError:
        raise HTTPException(403,"Collaboration activity denied")


@router.get("/collaborations")
def collaborations(request: Request):
    authorize(request,"projects.read")
    try:
        return request.app.state.projects.collaborations(request.app.state.core.guardian)
    except PermissionError:
        raise HTTPException(403, "Collaboration history denied")


@router.get("/availability")
def availability(request: Request):
    authorize(request, "agents.read")
    store = request.app.state.agents
    activity=store.activity()
    return {"areas": store.controls.list(), "running": [t for t in activity if t["state"] in {"running","stopping","pausing"}], "activity":activity}

@router.put("/availability")
def change_availability(body: AvailabilityInput, request: Request):
    store = request.app.state.agents
    try:
        with request.app.state.core.guardian.lock:
            authorize(request, "agents.read")
            authorize(request, "agents.write")
            store.controls.set(body.kind, body.name, body.enabled)
            return availability(request)
    except ValueError:
        raise HTTPException(422, "Invalid availability preference")
