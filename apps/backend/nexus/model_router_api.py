"""Authenticated model catalog and explainable route preview."""
import asyncio
import httpx
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from nexus.model_router import hardware_budget, identity, route
from nexus.model_providers import OllamaCatalog
from nexus.resources import snapshot, gpu_snapshot

router=APIRouter(prefix="/api/v1/model-router")


class Body(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Profile(Body):
    profile: dict
    expected_revision: int=Field(ge=0,strict=True)
    confirmed: StrictBool


class Remove(Body):
    name: str=Field(min_length=1,max_length=200)
    digest: str=Field(min_length=64,max_length=71)
    expected_revision: int=Field(ge=1,strict=True)
    confirmed: StrictBool


class Preview(Body):
    task: Literal["chat","planning","coding","reasoning","embedding","vision"]
    context_tokens: int=Field(ge=1,le=1048576,strict=True)
    preference: Literal["balanced","quality","speed"]="balanced"


async def checked(request,operation):
    g=request.app.state.core.guardian
    try:
        with g.lock:
            g.require("models.read")
            epoch=g.epoch
        installed=await OllamaCatalog().installed()
        with g.lock:
            g.require("models.read")
            if epoch!=g.epoch:
                raise PermissionError("Revoked")
            return operation(g,installed)
    except PermissionError:
        raise HTTPException(403,"Model routing denied")
    except (ValueError,TypeError,KeyError,AttributeError):
        raise HTTPException(422,"Invalid model or route")
    except (httpx.HTTPError,TimeoutError,OSError,RuntimeError):
        raise HTTPException(503,"Local provider or resources unavailable")


@router.get("/catalog")
async def catalog(request: Request):
    return await checked(request,lambda g,installed:{"installed":installed,"profiles":request.app.state.model_catalog.list(g),"revisions":request.app.state.model_catalog.revisions(g)})


@router.post("/profiles")
async def save(body: Profile,request: Request):
    if body.confirmed is not True:
        raise HTTPException(403,"Explicit profile approval required")
    return await checked(request,lambda g,installed:request.app.state.model_catalog.save(g,body.profile,installed,body.expected_revision,body.confirmed))


@router.post("/profiles/remove")
def remove(body: Remove,request: Request):
    try:
        return request.app.state.model_catalog.remove(request.app.state.core.guardian,body.name,body.digest,body.expected_revision,body.confirmed)
    except PermissionError:
        raise HTTPException(403,"Profile removal denied")
    except ValueError:
        raise HTTPException(422,"Invalid or stale profile")


@router.post("/preview")
async def preview(body: Preview,request: Request):
    def select(g,installed):
        g.require("resources.read")
        budget=hardware_budget(snapshot(request.app.state.db.parent),gpu_snapshot())
        profiles=[x["profile"] for x in request.app.state.model_catalog.list(g)]
        return route(profiles,installed,budget,body.task,body.context_tokens,body.preference)
    return await checked(request,select)


class Generate(Body):
    prompt: str = Field(min_length=1, max_length=16000)
    task: Literal["chat","planning","coding","reasoning"] = "chat"
    context_tokens: int = Field(ge=256, le=1048576, strict=True)
    output_tokens: int = Field(ge=1, le=1024, strict=True)
    preference: Literal["balanced","quality","speed"] = "balanced"
    max_attempts: int = Field(default=1, ge=1, le=3, strict=True)
    name: str | None = Field(default=None,min_length=1,max_length=200)
    digest: str | None = Field(default=None,min_length=64,max_length=71)
    confirmed: StrictBool


class Embed(Body):
    name: str = Field(min_length=1,max_length=200)
    digest: str = Field(min_length=64,max_length=71)
    text: str = Field(min_length=1,max_length=16000)
    context_tokens: int = Field(ge=256,le=1048576,strict=True)
    expected_dimensions: int | None = Field(default=None,ge=1,le=16384,strict=True)
    confirmed: StrictBool


@router.post("/generate")
async def generate(body: Generate, request: Request, provider: Literal["ollama"] = "ollama"):
    from nexus.model_router_runtime import generate_local
    if not body.confirmed:
        raise HTTPException(403, "Explicit inference confirmation required")
    if body.output_tokens >= body.context_tokens:
        raise HTTPException(422, "Output must fit within context")
    try:
        if (body.name is None) != (body.digest is None):
            raise ValueError("Exact name and digest must be supplied together")
        pinned = identity(body.name,body.digest) if body.name is not None else None
        request.app.state.core.guardian.require("models.read")
        return await generate_local(
            request.app.state.core.guardian, request.app.state.model_catalog,
            request.app.state.db.parent, body.prompt, body.task, body.context_tokens,
            body.output_tokens, body.preference, body.max_attempts, None, pinned)
    except PermissionError:
        raise HTTPException(403, "Inference denied or revoked")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422, "Invalid inference or provider response")
    except (httpx.HTTPError, TimeoutError, RuntimeError, OSError):
        raise HTTPException(503, "Local inference unavailable")


@router.post("/embed")
async def embed(body: Embed, request: Request, provider: Literal["ollama"] = "ollama"):
    from nexus.model_router_runtime import embed_local
    if not body.confirmed:
        raise HTTPException(403, "Explicit embedding confirmation required")
    try:
        request.app.state.core.guardian.require("models.read")
        return await embed_local(
            request.app.state.core.guardian, request.app.state.model_catalog,
            request.app.state.db.parent, body.name, body.digest, body.text,
            body.context_tokens, body.expected_dimensions, None)
    except PermissionError:
        raise HTTPException(403, "Embedding denied or revoked")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422, "Invalid embedding or model identity")
    except (httpx.HTTPError, TimeoutError, RuntimeError, OSError):
        raise HTTPException(503, "Local embedding unavailable")
