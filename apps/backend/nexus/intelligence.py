import json
import asyncio
import sqlite3
import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1")
OLLAMA = "http://127.0.0.1:11434"
generation = asyncio.Semaphore(1)
STOPPED_CHUNK = json.dumps({"error": "Generation stopped", "reason": "guardian_stop", "done": True}) + "\n"

def client():
    return httpx.AsyncClient(base_url=OLLAMA, trust_env=False, follow_redirects=False,
                             timeout=httpx.Timeout(60, connect=3))

class ChatInput(BaseModel):
    model: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=16000)

async def models():
    async with client() as c:
        response = await c.get("/api/tags")
        response.raise_for_status()
        return [item["name"] for item in response.json()["models"] if isinstance(item.get("name"), str)]

def authorize(request: Request, action: str):
    try:
        request.app.state.core.guardian.require(action)
    except PermissionError:
        raise HTTPException(403, "Forbidden")

@router.get("/models")
async def list_models(request: Request):
    authorize(request, "models.read")
    try:
        return {"models": await models()}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, "Local model provider unavailable")

@router.post("/chat")
async def chat(body: ChatInput, request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "chat.generate")
        epoch = guardian.epoch
    from nexus.resources import admit
    try:
        admit(request.app.state.db.parent)
    except (RuntimeError, OSError):
        raise HTTPException(503, "Insufficient local resources")
    try:
        available = await models()
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, "Local model provider unavailable")
    if body.model not in available:
        raise HTTPException(400, "Model not installed locally")
    if generation.locked():
        raise HTTPException(429, "Generation already running")

    async def stream():
        async with generation:
            try:
                async with asyncio.timeout(180):
                    async with client() as c:
                        async with c.stream("POST", "/api/chat", json={
                            "model": body.model, "messages": [{"role": "user", "content": body.message}],
                            "stream": True, "options": {"num_predict": 1024, "num_ctx": 2048},
                            "keep_alive": 0
                        }) as response:
                            response.raise_for_status()
                            lines = response.aiter_lines()
                            while True:
                                if guardian.status()["stopped"] or guardian.epoch != epoch:
                                    yield STOPPED_CHUNK
                                    return
                                if await request.is_disconnected():
                                    return
                                pending = asyncio.create_task(anext(lines))
                                try:
                                    while not pending.done():
                                        await asyncio.wait({pending}, timeout=0.1)
                                        if guardian.status()["stopped"] or guardian.epoch != epoch:
                                            pending.cancel()
                                            await asyncio.gather(pending, return_exceptions=True)
                                            yield STOPPED_CHUNK
                                            return
                                    try:
                                        line = pending.result()
                                    except StopAsyncIteration:
                                        break
                                finally:
                                    if not pending.done():
                                        pending.cancel()
                                        await asyncio.gather(pending, return_exceptions=True)
                                if not line:
                                    continue
                                item = json.loads(line)
                                if item.get("error"):
                                    raise ValueError("Provider error")
                                content = item.get("message", {}).get("content", "")
                                if not isinstance(content, str):
                                    raise ValueError("Invalid content")
                                done = item.get("done") is True
                                yield json.dumps({"content": content, "done": done}) + "\n"
                                if done:
                                    return
                            raise ValueError("Incomplete stream")
            except (httpx.HTTPError, ValueError, TypeError, AttributeError, TimeoutError, sqlite3.Error):
                yield json.dumps({"error": "Local generation failed", "done": True}) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")
