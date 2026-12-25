"""Fixed local routes for request-bound attachment transfer; no download route."""
import asyncio
import json
import re
import sqlite3
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from nexus.chat_upload import CHUNK_BYTES

router = APIRouter(prefix="/api/v1/chat/uploads")


async def body(request, limit, media):
    if (request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != media
            or request.headers.get("content-encoding", "identity").lower() != "identity"):
        raise HTTPException(415, "Unsupported upload format")
    declared = request.headers.get("content-length")
    if declared is not None:
        if not re.fullmatch(r"[0-9]{1,12}", declared):
            raise HTTPException(400, "Invalid content length")
        if int(declared) > limit:
            raise HTTPException(413, "Upload body exceeds limit")
    data = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(chunk) > limit-len(data):
                    raise HTTPException(413, "Upload body exceeds limit")
                data.extend(chunk)
    except TimeoutError as error:
        raise HTTPException(408, "Upload timeout") from error
    except ClientDisconnect as error:
        raise HTTPException(400, "Upload interrupted") from error
    if declared is not None and int(declared) != len(data):
        raise HTTPException(400, "Content length mismatch")
    return bytes(data)


async def call(method, *args):
    try:
        return await run_in_threadpool(method, *args)
    except PermissionError as error:
        raise HTTPException(403, "Chat upload denied") from error
    except ValueError as error:
        raise HTTPException(422, "Invalid or unavailable chat upload") from error
    except (RuntimeError, OSError, sqlite3.Error) as error:
        raise HTTPException(503, "Chat upload unavailable") from error


@router.post("/{request_id}", status_code=201)
async def begin(request_id: UUID, request: Request):
    raw = await body(request, 4096, "application/json")
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or set(value) != {"files"}:
            raise ValueError("Invalid declaration")
    except (ValueError, RecursionError) as error:
        raise HTTPException(422, "Invalid attachment declaration") from error
    return await call(request.app.state.chat_uploads.begin, str(request_id), value["files"])


@router.get("/capabilities")
def capabilities(request: Request):
    # Availability only, not an authorization to transfer.
    uploads = request.app.state.chat_uploads
    return {"available": uploads.enabled and not uploads.closed, "session_only": True}


@router.get("/{request_id}")
async def status(request_id: UUID, request: Request):
    return await call(request.app.state.chat_uploads.status, str(request_id))


@router.put("/{request_id}/files/{index}/chunk")
async def append(request_id: UUID, index: int, request: Request,
                 offset: int = Query(ge=0, le=8*1024*1024)):
    if not 0 <= index < 4:
        raise HTTPException(422, "Invalid attachment index")
    uploads = request.app.state.chat_uploads
    await call(uploads.status, str(request_id))
    data = await body(request, CHUNK_BYTES, "application/octet-stream")
    return await call(uploads.append, str(request_id), index, offset, data)


@router.delete("/{request_id}")
async def discard(request_id: UUID, request: Request):
    return await call(request.app.state.chat_uploads.discard, str(request_id))
