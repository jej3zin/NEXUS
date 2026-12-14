import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.schema import initialize_schema
from nexus.specialist_benchmark import Provider, compare
from nexus.specialist_evaluation import FIXTURES, history


@pytest.fixture
def setup(tmp_path, monkeypatch):
    path = tmp_path / "nexus.db"
    initialize_schema(path)
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({
        "agents.read", "agents.run", "agents.write", "models.read", "chat.generate",
    })))
    monkeypatch.setattr("nexus.specialist_benchmark.snapshot", lambda _: {"ram": {"available": 1024**3}})
    return store, guardian


def provider(handler, rows=None, local=True):
    if rows is None:
        rows = [{"name": "base", "digest": "a" * 64}, {"name": "next", "digest": "b" * 64}]
    return Provider(lambda: httpx.AsyncClient(base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)),
                    asyncio.Semaphore(1), AsyncMock(return_value=rows), AsyncMock(return_value=local))


def test_runner_uses_same_options_and_persists_real_scores(setup):
    store, guardian = setup
    expected = dict(FIXTURES["planner"])
    calls = []
    def handler(request):
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert body["tools"] == [] and body["keep_alive"] == 0
        assert body["options"]["temperature"] == 0
        assert len(body["messages"]) == 2
        calls.append(body)
        result = expected[body["messages"][1]["content"]] if body["model"] == "next" else "incorrect"
        return httpx.Response(200, json={"done": True, "done_reason": "stop", "message": {"content": result}})
    p = provider(handler)
    result = asyncio.run(compare(store, guardian, "planner", "base", "next", provider=p))
    assert result["candidate_passed"] == 3 and result["baseline_passed"] == 0
    assert result["better_on_suite"] and not result["model_improvement_verified"]
    assert [c["model"] for c in calls] == ["base", "next", "next", "base", "base", "next"]
    assert all(c["options"] == calls[0]["options"] for c in calls)
    assert history(store, "planner") == [result]
    assert not p.generation.locked()


@pytest.mark.parametrize("mode", ["remote", "same_digest", "truncated", "changed", "revoked", "oversized"])
def test_runner_fails_closed_without_partial_evidence(setup, mode):
    store, guardian = setup
    rows = [{"name": "base", "digest": "a" * 64}, {"name": "next", "digest": "b" * 64}]
    if mode == "same_digest":
        rows[1]["digest"] = rows[0]["digest"]
    calls = []
    async def handler(request):
        calls.append(request)
        if mode == "revoked":
            store.controls.set("agent", "planner", False)
            store.controls.set("agent", "planner", True)
            await asyncio.sleep(10)
        if mode == "changed":
            rows[1]["digest"] = "c" * 64
        if mode == "oversized":
            return httpx.Response(200, content=b"x" * 65537)
        return httpx.Response(200, json={"done": True, "done_reason": "length" if mode == "truncated" else "stop", "message": {"content": "ABC"}})
    p = provider(handler, rows, local=mode != "remote")
    with pytest.raises((ValueError, PermissionError)):
        asyncio.run(compare(store, guardian, "planner", "base", "next", provider=p))
    assert history(store, "planner") == []
    assert not p.generation.locked()
    assert len(calls) == (0 if mode in {"remote", "same_digest"} else 1)


@pytest.mark.parametrize("agent", sorted(FIXTURES))
def test_extended_suite_preserves_v1_and_reports_dimensions(setup, agent):
    from nexus.specialist_evaluation import EXTENDED_SUITE, fixtures_for
    store, guardian = setup
    fixtures = fixtures_for(agent, EXTENDED_SUITE)
    assert fixtures[:3] == FIXTURES[agent]
    assert len(fixtures) == 6
    expected = dict(fixtures)
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        answer = expected[body["messages"][1]["content"]] if body["model"] == "next" else "incorrect"
        return httpx.Response(200, json={"done": True, "done_reason": "stop", "message": {"content": answer}})

    result = asyncio.run(compare(store, guardian, agent, "base", "next", provider=provider(handler), suite=EXTENDED_SUITE))
    assert result["suite"] == EXTENDED_SUITE and result["total"] == 6
    assert result["candidate_passed"] == 6 and len(calls) == 12
    assert sum(d["total"] for d in result["dimensions"].values()) == 6
    assert history(store, agent) == [result]


def test_unknown_suite_rejected_before_inference(setup):
    store, guardian = setup
    p = provider(lambda _: pytest.fail("Unexpected inference"))
    with pytest.raises(ValueError):
        asyncio.run(compare(store, guardian, "planner", "base", "next", provider=p, suite="unknown"))
    p.installed.assert_not_called()
    assert history(store, "planner") == []


def test_measurements_persist_with_evaluation(setup):
    store, guardian = setup

    def handler(request):
        return httpx.Response(200, json={
            "done": True,
            "done_reason": "stop",
            "eval_count": 20,
            "eval_duration": 2000000000,
            "message": {"content": "ABC"},
        })

    result = asyncio.run(compare(
        store, guardian, "planner",
        "base", "next", provider=provider(handler)
    ))

    metrics = result["metrics"]

    assert metrics["version"] == 1

    for key in ("baseline", "candidate"):
        row = metrics[key]
        assert len(row["samples"]) == 3
        assert row["samples_with_token_counters"] == 3
        assert row["reported_tokens_per_second"] == 10
        assert 0 <= row["min_wall_ms"] <= row["median_wall_ms"] <= row["max_wall_ms"]

    assert history(store, "planner") == [result]
    assert result["model_improvement_verified"] is False
