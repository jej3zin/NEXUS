from uuid import UUID
from contextlib import closing
from typing import Literal
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field, StrictBool, ConfigDict
from nexus.guardian import Decision
from nexus.intelligence import authorize
from nexus.resources import admit
from nexus.agent_budget import (BudgetConflict, BudgetDenied, BudgetExpired, GenerationBusy,
                                audit_budget, audit_refusal, specialist_slot)

def check_resources(request, operation):
    try:
        admit(request.app.state.db.parent)
    except (RuntimeError, OSError):
        audit_refusal(request.app.state.core.guardian, operation, "resources")
        raise HTTPException(503,"Insufficient local resources")

router = APIRouter(prefix="/api/v1/agents")

class TaskInput(BaseModel):
    agent: str
    goal: str = Field(min_length=1,max_length=4000)

@router.post("/tasks",status_code=201)
def submit(body: TaskInput, request: Request):
    authorize(request,"agents.write")
    try:
        with audit_budget(request.app.state.core.guardian, "submit"):
            return request.app.state.agents.submit(body.agent,body.goal)
    except PermissionError:
        raise HTTPException(409,"Agent or area disabled")
    except ValueError:
        raise HTTPException(422,"Invalid task or queue full")

class TaskControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool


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
    check_resources(request, "run")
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

from nexus.agent_planning import execute, _execute_reserved
import httpx

class ProjectDotRef(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project_id: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    task_key: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")
    checkpoint: str = Field(pattern=r"^[0-9a-f]{64}$")


class DotPreviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agent: Literal["planner", "archivist", "reviewer"]
    provider: Literal["ollama", "llamacpp", "localai"]
    model: str = Field(min_length=66, max_length=265)
    skill: str | None = Field(max_length=44)
    goal: str = Field(min_length=1, max_length=4000)
    confirmed: StrictBool
    project_ref: ProjectDotRef | None = None


def check_project_dot(body, request):
    if body.project_ref is None:
        return None
    if body.provider != "ollama" or body.skill is not None:
        raise PermissionError("Project Dot requires text-only Ollama")
    authorize(request, "projects.read")
    authorize(request, "agents.read")
    from nexus.project_dot import require_intent, require_advisory_capacity
    ref = body.project_ref.model_dump()
    state = request.app.state
    with state.core.guardian.lock, closing(state.agents.connect()) as db:
        epoch = state.core.guardian.epoch
        db.execute("BEGIN")
        require_intent(db, ref, body.agent, body.goal)
        require_advisory_capacity(db, ref, state.agents.controls.profile(body.agent, db)["profile"])
        if state.core.guardian.status()["stopped"] or state.core.guardian.epoch != epoch:
            raise PermissionError("Project Dot review revoked")
    return ref


@router.post("/dots/preview")
async def dot_preview(body: DotPreviewInput, request: Request):
    if body.confirmed is not True:
        raise HTTPException(403, "Explicit preview required")
    authorize(request, "agents.read")
    from nexus.dot_preflight import preview
    from nexus.dot_dispatch import reviews
    from nexus.model_router_api import model_catalog, local_provider
    state = request.app.state
    try:
        with audit_budget(state.core.guardian, "preview"):
            project_ref = check_project_dot(body, request)
            receipt = await preview(state.core.guardian, state.agents.controls, model_catalog(request, body.provider),
                                 local_provider(request, body.provider), state.skills, state.db.parent,
                                 agent=body.agent, provider_name=body.provider, model=body.model,
                                 skill=body.skill, goal=body.goal)
            check_project_dot(body, request)
            return reviews.issue(state.core.guardian, receipt, project_ref=project_ref)
    except PermissionError:
        raise HTTPException(403, "Dot preview denied or revoked")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(409, "Dot references unavailable or incompatible")
    except (httpx.HTTPError, TimeoutError, RuntimeError, OSError):
        raise HTTPException(503, "Local Dot preview unavailable")


class DotDispatchInput(DotPreviewInput):
    review_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    permission_mode: Literal["task", "always", "persistent", "saved"] = "task"
    permission_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


@router.get("/dots/permission-capabilities")
def dot_permission_capabilities(request: Request):
    from nexus.dot_permissions_persistent import available
    authorize(request,"guardian.read")
    return {"persistent":available(request.app.state.core.guardian,request.app.state.agents)}


@router.get("/dots/permissions")
def dot_permissions(request: Request):
    from nexus.dot_dispatch import list_permissions
    try:
        return list_permissions(request.app.state.core.guardian,store=request.app.state.agents)
    except PermissionError:
        raise HTTPException(403, "Permission inspection denied")


@router.post("/dots/permissions/{key}/revoke")
def dot_revoke(key: str, body: TaskControl, request: Request):
    from nexus.dot_dispatch import TOKEN, revoke_permission
    if body.confirmed is not True or not TOKEN.fullmatch(key):
        raise HTTPException(403, "Explicit permission revocation required")
    try:
        if not revoke_permission(request.app.state.core.guardian,key,store=request.app.state.agents):
            raise HTTPException(409,"Standing permission absent or expired")
        return {"revoked":True}
    except PermissionError:
        raise HTTPException(403,"Permission revocation denied")



@router.post("/dots/dispatch")
async def dot_dispatch(body: DotDispatchInput, request: Request):
    if body.confirmed is not True or body.provider != "ollama":
        raise HTTPException(403, "Explicit Ollama Dot dispatch required")
    if (body.permission_mode == "saved") != (body.permission_id is not None):
        raise HTTPException(422, "Exact saved permission identity required")
    if body.permission_mode != "task" and (body.skill is not None or body.project_ref is not None):
        raise HTTPException(403, "Standing permission cannot authorize skills or project delegations")
    authorize(request, "agents.write")
    authorize(request, "agents.run")
    check_resources(request, "dot")
    try:
        with audit_budget(request.app.state.core.guardian, "dot"), specialist_slot(request.app.state.agents.path) as check_slot:
            return await _dispatch_reserved(body, request, check_slot)
    except GenerationBusy:
        raise HTTPException(409, "Generation busy")
    except BudgetConflict:
        raise HTTPException(409, "Dot budget unavailable")
    except BudgetDenied:
        raise HTTPException(403, "Dot budget denied")
    except (OSError, RuntimeError):
        raise HTTPException(503, "Specialist admission unavailable")


async def _dispatch_reserved(body, request, check_slot):
    from nexus.dot_dispatch import reviews, binding_for, issue_permission, require_permission, _audit_permission
    from nexus.dot_preflight import preview
    from nexus.dot_permissions_persistent import issue as issue_persistent, revoke_under_lease
    from nexus.model_router_api import model_catalog, local_provider
    state = request.app.state
    guardian, store = state.core.guardian, state.agents
    task = None
    try:
        project_ref = check_project_dot(body, request)
        reviewed = reviews.consume(guardian,body.review_id,agent=body.agent,provider=body.provider,
                                   model=body.model,skill=body.skill,goal=body.goal,project_ref=project_ref)
        catalog = model_catalog(request,body.provider)
        fresh = await preview(guardian,store.controls,catalog,local_provider(request,body.provider),
                              state.skills,state.db.parent,agent=body.agent,provider_name=body.provider,
                              model=body.model,skill=body.skill,goal=body.goal)
        if reviewed != fresh:
            raise PermissionError("Review changed")
        check_project_dot(body, request)
        binding = binding_for(guardian,fresh,body.review_id,project_ref=project_ref)
        actions = ("agents.write","agents.read","agents.run","models.read","resources.read","chat.generate")
        if project_ref is not None:
            actions += ("projects.read",)
        if body.skill is not None:
            actions += ("skills.read","skills.run")
        with guardian.authorized_publication(binding["guardian_epoch"],actions):
            from nexus.intelligence import background_busy
            if background_busy():
                raise GenerationBusy()
            check_slot(store.controls.profile(body.agent)["profile"])
            permission_id = body.permission_id
            if body.permission_mode == "always":
                permission_id = issue_permission(guardian,binding)
            elif body.permission_mode == "persistent":
                permission_id = issue_persistent(guardian,store,binding)
            try:
                if permission_id is not None:
                    binding = binding_for(guardian,fresh,body.review_id,permission_id)
                    require_permission(guardian,permission_id,binding,store=store)
                    _audit_permission(guardian,"dot.permission.use","allow")
                task = store.submit_dot(body.agent,body.goal,binding)["id"]
            except BaseException:
                # Failed admission does not leave a newly created permission.
                if body.permission_mode == "always":
                    guardian.dot_permissions.pop(permission_id,None)
                elif body.permission_mode == "persistent":
                    revoke_under_lease(guardian,store,permission_id)
                raise
        # The exact queue binding is independently checked by the normal planning engine.
        return await _execute_reserved(check_slot,store,state.memory,guardian,task,None,state.skills,
                             catalog=catalog,root=state.db.parent,dot_review=body.review_id)
    except (BudgetConflict, BudgetDenied, BudgetExpired):
        raise
    except PermissionError:
        raise HTTPException(403,"Dot dispatch denied or revoked")
    except (ValueError,KeyError,TypeError,AttributeError):
        raise HTTPException(409,"Dot intent unavailable, changed or already consumed")
    except (httpx.HTTPError,TimeoutError,RuntimeError,OSError):
        raise HTTPException(503,"Local Dot dispatch failed")
    finally:
        if task is not None:
            # Admission failures must not leave a reusable queued Dot.
            store.transition(task,"queued","interrupted")


class ConsultationTurn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    user: str=Field(min_length=1,max_length=1000)
    assistant: str=Field(min_length=1,max_length=1000)


class PlanInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    model: str | None = Field(default=None,min_length=1,max_length=200)
    provider: Literal["ollama","llamacpp","localai"]="ollama"
    conversation: StrictBool=False
    knowledge_context: StrictBool=False
    history: list[ConsultationTurn]=Field(default_factory=list,max_length=3)
    confirmed: StrictBool=False

@router.post("/tasks/{task}/plan")
async def plan(task: UUID, body: PlanInput, request: Request):
    authorize(request,"agents.run")
    check_resources(request, "plan")
    if (body.conversation or body.knowledge_context or body.model is None or body.provider!="ollama") and not body.confirmed:
        raise HTTPException(403,"Explicit consultation required")
    if body.conversation:
        authorize(request,"agents.read")
    try:
        options={}
        if body.provider!="ollama" and body.model is not None:
            raise ValueError("Alternate provider requires reviewed selection")
        if body.model is None:
            from nexus.model_router_api import model_catalog, local_provider
            authorize(request,"models.read")
            authorize(request,"resources.read")
            options={"catalog":model_catalog(request,body.provider),"root":request.app.state.db.parent}
            if body.provider!="ollama":
                options["provider"]=local_provider(request,body.provider,True)
        return await execute(request.app.state.agents, request.app.state.memory,
                             request.app.state.core.guardian, str(task), body.model, request.app.state.skills, request.app.state.advanced_memory,
                             conversation=body.conversation,history=[t.model_dump() for t in body.history],
                              awareness_state=request.app.state,knowledge_context=body.knowledge_context,**options)
    except PermissionError:
        raise HTTPException(403,"Forbidden or stopped")
    except GenerationBusy:
        raise HTTPException(409,"Generation busy")
    except ValueError:
        raise HTTPException(409,"Task or model unavailable")
    except (httpx.HTTPError, TimeoutError, KeyError, TypeError, OSError, RuntimeError, AttributeError):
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
    suite: Literal["specialist-exact-v1","specialist-exact-v2"]="specialist-exact-v1"
    confirmed: StrictBool


@router.post("/evaluations/{agent}")
async def evaluate_specialist(agent: str, body: ComparisonInput, request: Request):
    if body.confirmed is not True:
        raise HTTPException(403,"Explicit evaluation required")
    authorize(request,"agents.run")
    check_resources(request, "comparison")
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
