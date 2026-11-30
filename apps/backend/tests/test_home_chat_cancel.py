import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from nexus import intelligence
from nexus.media_input import MediaCanceled


def test_cancel_during_preparation_releases_request(monkeypatch):
    async def scenario():
        request_id = uuid4()
        body = intelligence.ChatInput(model="local", message="test", request_id=request_id)
        request = SimpleNamespace()
        entered = asyncio.Event()
        resume = asyncio.Event()

        async def prepare(body, request, canceled):
            entered.set()
            await resume.wait()
            assert canceled.is_set()
            raise MediaCanceled()

        monkeypatch.setattr(intelligence, "authorize", lambda *args: None)
        monkeypatch.setattr(intelligence, "prepare_chat", prepare)
        pending = asyncio.create_task(intelligence.chat(body, request))
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
            assert await intelligence.cancel_chat(request_id, request) == {"requested": True}
            resume.set()
            response = await asyncio.wait_for(pending, timeout=2)
            assert [chunk async for chunk in response.body_iterator] == [intelligence.CANCELED_CHUNK]
            assert request_id not in intelligence.active_generations
            with pytest.raises(HTTPException) as exc:
                await intelligence.cancel_chat(request_id, request)
            assert exc.value.status_code == 404
        finally:
            resume.set()
            if not pending.done():
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            intelligence.active_generations.pop(request_id, None)

    asyncio.run(scenario())


def test_preparation_failure_releases_request(monkeypatch):
    async def scenario():
        body = intelligence.ChatInput(model="local", message="test", request_id=uuid4())

        async def prepare(*args):
            raise HTTPException(422, "Invalid")

        monkeypatch.setattr(intelligence, "authorize", lambda *args: None)
        monkeypatch.setattr(intelligence, "prepare_chat", prepare)
        with pytest.raises(HTTPException):
            await intelligence.chat(body, SimpleNamespace())
        assert body.request_id not in intelligence.active_generations

    asyncio.run(scenario())


def test_interruptible_io_cancels_pending_coroutine():
    async def scenario():
        entered = asyncio.Event()
        cleaned = asyncio.Event()
        interrupted = asyncio.Event()

        async def provider():
            entered.set()
            try:
                await asyncio.sleep(60)
            finally:
                cleaned.set()

        task = asyncio.create_task(intelligence.await_interruptible(provider(), interrupted.is_set))
        await asyncio.wait_for(entered.wait(), 2)
        interrupted.set()
        with pytest.raises(MediaCanceled):
            await asyncio.wait_for(task, 2)
        assert cleaned.is_set()

    asyncio.run(scenario())
