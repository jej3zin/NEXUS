"""Versioned, opt-in local model catalog adapters."""

import asyncio
from contextlib import closing
from dataclasses import dataclass
import json
import os
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
import httpx
from pydantic import BaseModel, ConfigDict, StrictBool

from nexus.intelligence import authorize, await_interruptible
from nexus.media_input import MediaCanceled
from nexus.model_providers import OllamaCatalog
from nexus.model_router import NAME
from nexus.technology_registry import database, inventory, last_review

router = APIRouter(prefix="/api/v1/adapters")
Provider = Literal["ollama", "llama-cpp", "localai"]


@dataclass(frozen=True)
class Service:
    endpoint: str
    revision_variable: str


OPTIONAL = {
    "llama-cpp": Service("http://127.0.0.1:8081/v1/models", "NEXUS_LLAMA_CPP_REVIEWED_REVISION"),
    "localai": Service("http://127.0.0.1:8082/v1/models", "NEXUS_LOCALAI_REVIEWED_REVISION"),
}


class Probe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Provider
    confirmed: StrictBool


def configuration(request, provider, candidates):
    if provider == "ollama":
        return "existing", 0
    candidate = candidates.get(provider)
    if not candidate or not candidate.revision:
        return "unregistered", 0
    service = OPTIONAL[provider]
    if os.environ.get(service.revision_variable) != candidate.revision:
        return "unconfigured", 0
    with closing(database(request)) as db:
        event, state = last_review(db, provider, candidate.digest())
    return ("configured" if state == "reviewed" else "review_required"), event


@router.get("")
def adapters(request: Request):
    authorize(request, "models.read")
    candidates = {item.id: item for item in inventory().technologies}
    return {"version": 1, "items": [
        {"provider": key, "operation": "models.list", "state": configuration(request, key, candidates)[0]}
        for key in ("ollama", *OPTIONAL)
    ]}


def normalize_models(data):
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) > 100:
        raise ValueError("Invalid model catalog")
    names = set()
    for row in rows:
        name = row.get("id") if isinstance(row, dict) else None
        if (not isinstance(name, str) or not NAME.fullmatch(name) or ".." in name
                or "://" in name or name in names):
            raise ValueError("Invalid model identifier")
        names.add(name)
    return sorted(names)


async def optional_models(service: Service):
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=3) as client:
        async with client.stream("GET", service.endpoint, headers={"Accept": "application/json", "Accept-Encoding": "identity"}) as response:
            response.raise_for_status()
            if (response.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"
                    or response.headers.get("content-encoding", "identity").lower() != "identity"):
                raise ValueError("Unsupported catalog response")
            raw = bytearray()
            async for chunk in response.aiter_raw(chunk_size=4096):
                raw.extend(chunk)
                if len(raw) > 256 * 1024:
                    raise ValueError("Catalog too large")
            return normalize_models(json.loads(raw))


async def model_names(provider):
    if provider == "ollama":
        return [item["name"] for item in await OllamaCatalog().installed()]
    return await optional_models(OPTIONAL[provider])


@router.post("/models")
async def probe_models(body: Probe, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "adapters.models.read")
        if not body.confirmed:
            raise HTTPException(403, "Explicit catalog query required")
        candidates = {item.id: item for item in inventory().technologies}
        observed = configuration(request, body.provider, candidates)
        if observed[0] not in ("existing", "configured"):
            raise HTTPException(403, "Adapter is not configured for this reviewed revision")
        epoch = guardian.epoch
    def stopped():
        return guardian.status()["stopped"] or guardian.epoch != epoch
    try:
        async with asyncio.timeout(10):
            names = await await_interruptible(model_names(body.provider), stopped)
    except MediaCanceled as error:
        raise HTTPException(403, "Catalog operation revoked") from error
    except (httpx.HTTPError, OSError, TimeoutError) as error:
        raise HTTPException(503, "Local provider unavailable") from error
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise HTTPException(502, "Invalid model catalog") from error
    with guardian.lock:
        if stopped() or configuration(request, body.provider, candidates) != observed:
            raise HTTPException(403, "Catalog operation revoked")
    return {"version": 1, "provider": body.provider, "models": names}
