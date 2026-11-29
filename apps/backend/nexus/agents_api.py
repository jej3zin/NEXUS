from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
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

class PlanInput(BaseModel):
    model: str | None = Field(...,min_length=1,max_length=200)
    provider: Literal["ollama","llamacpp","localai"] = "ollama"

@router.post("/tasks/{task}/plan")
async def plan(task: UUID, body: PlanInput, request: Request):
    authorize(request,"agents.run")
    check_resources(request)
    try:
        if body.provider != "ollama" and body.model is not None:
            raise ValueError("Alternate provider requires reviewed auto selection")
        options = {}
        if body.model is None:
            from nexus.model_router_api import model_catalog, local_provider
            options = {"catalog": model_catalog(request, body.provider), "root": request.app.state.db.parent}
            if body.provider != "ollama":
                options["provider"] = local_provider(request, body.provider, True)
        return await execute(request.app.state.agents, request.app.state.memory,
                             request.app.state.core.guardian, str(task), body.model, request.app.state.skills, request.app.state.advanced_memory, **options)
    except PermissionError:
        raise HTTPException(403,"Forbidden or stopped")
    except ValueError:
        raise HTTPException(409,"Task or model unavailable")
    except (httpx.HTTPError, TimeoutError, KeyError, TypeError, AttributeError, OSError, RuntimeError):
        raise HTTPException(503,"Local planning failed")


class AvailabilityInput(BaseModel):
    kind: str
    name: str
    enabled: bool = Field(strict=True)

@router.get("/availability")
def availability(request: Request):
    authorize(request, "agents.read")
    store = request.app.state.agents
    return {"areas": store.controls.list(), "running": [t for t in store.list() if t["state"] in {"running", "stopping"}]}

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
