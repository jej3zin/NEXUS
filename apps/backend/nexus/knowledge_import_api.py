"""Bounded native-client API; imported text is data, never executable instructions."""
import asyncio
import re
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from nexus import knowledge_ingest, knowledge_stage, knowledge_batch_review as review

router = APIRouter(prefix="/api/v1/learning/knowledge/imports")
Kind = Literal["txt", "jsonl", "json", "csv", "xml", "sqlite"]


async def bounded_body(request, limit, media_type):
    if (request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != media_type
            or request.headers.get("content-encoding", "identity").lower() != "identity"):
        raise HTTPException(415, "Unsupported upload encoding or media type")
    declared = request.headers.get("content-length")
    if declared is not None:
        if not re.fullmatch(r"[0-9]{1,12}", declared):
            raise HTTPException(400, "Invalid content length")
        if int(declared) > limit:
            raise HTTPException(413, "Upload exceeds limit")
    data = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(chunk) > limit - len(data):
                    raise HTTPException(413, "Upload exceeds limit")
                data.extend(chunk)
    except TimeoutError as error:
        raise HTTPException(408, "Upload timed out") from error
    except ClientDisconnect as error:
        raise HTTPException(400, "Upload interrupted") from error
    if declared is not None and int(declared) != len(data):
        raise HTTPException(400, "Content length mismatch")
    return bytes(data)


async def call(function, *args, **kwargs):
    try:
        return await run_in_threadpool(function, *args, **kwargs)
    except PermissionError as error:
        raise HTTPException(403, "Knowledge operation denied or revoked") from error
    except (ValueError, knowledge_stage.ImportCancelled) as error:
        raise HTTPException(422, "Invalid knowledge input, limit or stale preview") from error
    except (sqlite3.Error, RuntimeError, OSError) as error:
        raise HTTPException(503, "Local knowledge operation unavailable") from error


def services(request):
    return request.app.state.learning, request.app.state.core.guardian


def _preview(guardian, epoch, kind, data):
    meta, records = knowledge_stage.manifest(kind, data)
    with guardian.authorized_publication(epoch, review.READ_ACTIONS):
        return {**meta, "records": [{"ordinal": r.ordinal, "content": r.content,
                                     "digest": r.digest} for r in records]}


@router.post("/preview")
async def preview(request: Request, kind: Kind):
    _, guardian = services(request)
    epoch = await call(review.authorization_epoch, guardian, review.READ_ACTIONS)
    data = await bounded_body(request, knowledge_ingest.MAX_BYTES, "application/octet-stream")
    return await call(_preview, guardian, epoch, kind, data)


@router.post("/stage", status_code=201)
async def stage(request: Request, kind: Kind, digest: str = Query(pattern=r"^[0-9a-f]{64}$"),
                confirmed: Literal["true"] = Query()):
    store, guardian = services(request)
    epoch = await call(review.authorization_epoch, guardian, knowledge_stage.ACTIONS)
    data = await bounded_body(request, knowledge_ingest.MAX_BYTES, "application/octet-stream")
    return await call(knowledge_stage.stage, store, guardian, kind, data, digest,
                      confirmed=confirmed == "true", expected_epoch=epoch)


@router.get("/review")
async def review_preview(request: Request, source: str = Query(max_length=128)):
    store, guardian = services(request)
    return await call(review.review_preview, store, guardian, source)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(max_length=128)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    note: str = Field(min_length=1, max_length=2000)
    confirmed: StrictBool


@router.post("/review")
async def approve(request: Request):
    store, guardian = services(request)
    epoch = await call(review.authorization_epoch, guardian, review.REVIEW_ACTIONS)
    data = await bounded_body(request, 32768, "application/json")
    try:
        body = ReviewInput.model_validate_json(data)
    except ValidationError as error:
        raise HTTPException(422, "Invalid knowledge review") from error
    return await call(review.approve_batch, store, guardian, body.source, body.digest,
                      body.note, confirmed=body.confirmed, expected_epoch=epoch)
