"""Authenticated same-user skill management. No agent-facing lifecycle mutation."""
from typing import Literal
import httpx
from nexus.skill_suggestions import suggest
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

router = APIRouter(prefix="/api/v1/skills")


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Proposal(StrictBody):
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")
    description: str = Field(min_length=1,max_length=500)
    kind: Literal["text.normalize","text.lower","text.upper","text.words","memory.count"]
    learning_id: UUID
    dependencies: list[dict] = Field(default_factory=list,max_length=3)
    fixtures: list[dict] = Field(default_factory=list,max_length=8)


class Confirm(StrictBody):
    confirmed: StrictBool


class Review(Confirm):
    decision: Literal["approved","rejected"]
    note: str = Field(min_length=1,max_length=1000)


class Run(StrictBody):
    text: str = Field(min_length=1,max_length=200)


def call(request, method, *args):
    try:
        return getattr(request.app.state.skills, method)(request.app.state.core.guardian, *args)
    except PermissionError:
        raise HTTPException(403,"Skill operation denied")
    except KeyError:
        raise HTTPException(404,"Unknown skill version")
    except ValueError:
        raise HTTPException(409,"Invalid skill or lifecycle transition")


@router.get("")
def listing(request: Request):
    return call(request, "list")


@router.get("/audit")
def audit(request: Request):
    return call(request, "audit")


@router.post("", status_code=201)
def propose(body: Proposal, request: Request):
    return call(request, "propose", request.app.state.learning, body.slug, body.description, body.kind, str(body.learning_id), body.dependencies, body.fixtures)


@router.post("/{slug}/{version}/evaluate")
def evaluate(slug: str, version: int, request: Request):
    return call(request, "validate", slug, version)


@router.post("/{slug}/{version}/review")
def review(slug: str, version: int, body: Review, request: Request):
    return call(request, "review", slug, version, body.decision, body.note, body.confirmed)


@router.post("/{slug}/{version}/activate")
def activate(slug: str, version: int, body: Confirm, request: Request):
    return call(request, "activate", slug, version, body.confirmed)


@router.post("/{slug}/{version}/deactivate")
def deactivate(slug: str, version: int, body: Confirm, request: Request):
    return call(request, "deactivate", slug, version, body.confirmed)


@router.post("/{slug}/{version}/run")
def run(slug: str, version: int, body: Run, request: Request):
    return call(request, "run", slug, version, body.text)

class Compare(StrictBody):
    baseline: int = Field(ge=1,le=100,strict=True)


@router.get("/active")
def active(request: Request):
    return call(request, "discover")


@router.post("/{slug}/{version}/compare")
def compare(slug: str, version: int, body: Compare, request: Request):
    return call(request, "compare", slug, version, body.baseline)


class Suggest(StrictBody):
    learning_id: UUID
    model: str = Field(min_length=1,max_length=200)


@router.post("/suggest")
async def suggestion(body: Suggest, request: Request):
    try:
        return await suggest(request.app.state.core.guardian, request.app.state.learning,
                             request.app.state.db, str(body.learning_id), body.model)
    except PermissionError:
        raise HTTPException(403,"Suggestion denied")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422,"Invalid learning or suggestion")
    except (httpx.HTTPError, OSError, RuntimeError, TimeoutError):
        raise HTTPException(503,"Local model unavailable")
