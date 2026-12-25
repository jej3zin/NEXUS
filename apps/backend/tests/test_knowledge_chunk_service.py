import asyncio

import pytest

from nexus import knowledge_chunk_service as service
from test_knowledge_chunks import Store, Guardian, seed, ident
from test_knowledge_index_scheduler import make, until


def test_routed_refresh_and_search(tmp_path, monkeypatch):
    store = Store(tmp_path / "db")
    seed(store, 2, "astronomia")
    guardian = Guardian()
    calls = []
    async def route(g, store, catalog, provider, name, model_digest, context,
                    confirmed, operation, write=False, **kwargs):
        calls.append((confirmed, write, kwargs))
        async def vector(text):
            return [1, 0]
        async def admit():
            pass
        return await operation(vector, lambda d: "space", guardian.check, admit)
    monkeypatch.setattr(service, "_route", route)
    base = (guardian, store, None, None, "model", "digest", 4096)
    result = asyncio.run(service.refresh(*base, 2, "", 2, True, expected_epoch=0))
    assert result["done"] and result["processed"] == 2
    page = asyncio.run(service.search(*base, "astronomia", "", -1, 10, True))
    assert len(page["items"]) == 2 and page["ranking_scope"] == "page"
    assert page["items"][0]["memory_id"] == ident(1)
    assert page["verified"] is False
    assert calls == [(True, True, {"expected_epoch": 0}), (True, False, {})]


def test_invalid_query(tmp_path):
    with pytest.raises(ValueError):
        asyncio.run(service.search(None, None, None, None, "model", "digest", 4096,
                                   " ", "", -1, 10, True))


def test_scheduler_advances_and_restarts_sweep():
    async def scenario():
        calls = []
        async def refresh(config, epoch):
            calls.append(config["cursor"])
            done = len(calls) == 2
            return {"processed": 1, "reused": 0, "completed_memories": 1,
                    "done": done, "next_cursor": None if done else ident(1)}
        scheduler, _, _, _ = make(refresh=refresh)
        await scheduler.start({"scope": "chunks"}, True)
        try:
            await until(lambda: scheduler.report.get("done") is True)
            assert calls == ["", ident(1)]
            assert scheduler.status()["window"] is None
            await until(lambda: len(calls) == 3)
            assert calls[-1] == ""
        finally:
            await scheduler.close()
    asyncio.run(scenario())


def test_scheduler_does_not_advance_after_failure():
    async def scenario():
        calls = []
        async def refresh(config, epoch):
            calls.append(config["cursor"])
            if len(calls) == 1:
                raise RuntimeError("provider unavailable")
            return {"processed": 1, "reused": 0, "completed_memories": 1,
                    "done": True, "next_cursor": None}
        scheduler, _, _, _ = make(refresh=refresh)
        await scheduler.start({"scope": "chunks"}, True)
        try:
            await until(lambda: scheduler.report.get("done") is True)
            assert calls == ["", ""]
        finally:
            await scheduler.close()
    asyncio.run(scenario())
