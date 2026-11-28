from uuid import UUID
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/agents")

class TaskInput(BaseModel):
    agent: str
    goal: str = Field(min_length=1,max_length=4000)

@router.post("/tasks",status_code=201)
def submit(body: TaskInput, request: Request):
    authorize(request,"agents.write")
    try:
        return request.app.state.agents.submit(body.agent,body.goal)
    except ValueError:
        raise HTTPException(422,"Invalid task or queue full")

@router.get("/tasks")
def tasks(request: Request):
    authorize(request,"agents.read")
    return request.app.state.agents.list()

@router.post("/tasks/{task}/run")
def run(task: UUID, request: Request):
    authorize(request,"agents.run")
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
