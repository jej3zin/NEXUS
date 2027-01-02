"""Real SQLite and control flow. Mock provider responses, never a live model."""
import asyncio
from contextlib import closing
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from nexus import agent_planning as planning, agent_usage, model_router_execution
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.model_compatible import CompatibleProvider
from nexus.schema import check_schema, initialize_schema, SCHEMA_VERSION


@pytest.fixture
def setup(tmp_path, monkeypatch):
    path = tmp_path / "usage.db"
    initialize_schema(path)
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(frozenset({
        "agents.run","models.read","resources.read","chat.generate","memory.read","guardian.stop"})))
    task = store.submit("planner", "Private objective")["id"]
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    monkeypatch.setattr(planning, "snapshot", lambda _: {"ram":{"available":2**30}})
    return store, guardian, task


def invoke(setup, handler):
    store, guardian, task = setup
    memory = SimpleNamespace(search=lambda query, limit: [])
    with patch.object(planning, "client", lambda: httpx.AsyncClient(
            base_url="http://fixture", transport=httpx.MockTransport(handler))):
        return asyncio.run(planning.execute(store, memory, guardian, task, "local"))


def test_all_rounds_are_counted_once_across_restart(setup, monkeypatch):
    store, guardian, task = setup
    ticks = iter((0, 2000000000, 2100000000, 3100000000))
    monkeypatch.setattr(agent_usage, "monotonic_ns", lambda: next(ticks))
    messages = iter([{"tool_calls":[{"function":{"name":"memory_search",
                      "arguments":{"query":"private phrase"}}}]}, {"content":"Private result"}])

    def handler(request):
        message = next(messages)
        return httpx.Response(200, json={"model":"local","done":True,"message":message,
            "prompt_eval_count":10 if "tool_calls" in message else 18,
            "eval_count":4 if "tool_calls" in message else 9})

    assert invoke(setup, handler)["result"] == "Private result"
    expected = dict(calls=2, wall_us=3000000, input_samples=2, input_tokens=28,
                    output_samples=2, output_tokens=13, output_us=3000000)
    assert store.execution_evidence("planner")["usage"] == expected
    assert store.execution_evidence("reviewer")["usage"] is None
    store.close()
    reopened = AgentTasks(store.path)
    assert reopened.execution_evidence("planner")["usage"] == expected
    with closing(reopened.connect()) as db:
        rows = db.execute("SELECT * FROM agent_inference_usage ORDER BY id").fetchall()
        assert [tuple(r)[1:] for r in rows] == [(task,2000000,10,4),(task,1000000,18,9)]


@pytest.mark.parametrize("bad", [None, True, -1, 5.5, "12", 1048577])
def test_missing_or_invalid_counters_are_not_estimates(setup, bad):
    store, _, _ = setup
    def handler(request):
        return httpx.Response(200, json={"model":"local","done":True,"message":{"content":"OK"},
                                        "prompt_eval_count":bad,"eval_count":bad})
    assert invoke(setup, handler)["state"] == "completed"
    usage = store.execution_evidence("planner")["usage"]
    assert usage["calls"] == 1 and usage["wall_us"] > 0
    assert usage["input_samples"] == usage["output_samples"] == 0
    assert usage["input_tokens"] is usage["output_tokens"] is usage["output_us"] is None


@pytest.mark.parametrize("mode", ["cancel", "wrong_model", "truncated", "failed", "denied"])
def test_failure_never_creates_a_success_receipt(setup, mode):
    store, guardian, task = setup
    if mode == "denied":
        guardian.set_stopped(True)
    def handler(request):
        if mode == "cancel":
            raise asyncio.CancelledError()
        if mode == "failed":
            return httpx.Response(500)
        return httpx.Response(200, json={"model":"other" if mode=="wrong_model" else "local",
            "done":True, "done_reason":"length", "eval_count":17, "message":{"content":"discard"}})
    with pytest.raises({"cancel":asyncio.CancelledError, "failed":httpx.HTTPStatusError,
                        "denied":PermissionError}.get(mode, ValueError)):
        invoke(setup, handler)
    assert store.get(task)["result"] is None
    usage = store.execution_evidence("planner")["usage"]
    if mode == "denied":
        assert usage is None
    else:
        assert usage["calls"] == 1 and usage["wall_us"] > 0
        assert usage["output_tokens"] == (17 if mode == "truncated" else None)


@pytest.mark.parametrize("name", ["llamacpp","localai"])
def test_compatible_counter_source_is_outer_envelope_only(setup, monkeypatch, name):
    store, guardian, task = setup
    with patch("nexus.model_compatible.read_manifest", return_value=(12555, {"local":"a"*64})):
        provider = CompatibleProvider(store.path.parent, name)
    provider._request = AsyncMock(return_value={"model":"local",
        "usage":{"prompt_tokens":11,"completion_tokens":0},
        "choices":[{"finish_reason":"stop","message":{"content":"OK","usage":{"completion_tokens":99}}}]})
    selected = {"profile":{"name":"local"},"identity":"local@"+"a"*64}
    monkeypatch.setattr(model_router_execution, "planning_selection", AsyncMock(return_value=selected))
    assert asyncio.run(planning.execute(store,None,guardian,task,None,provider=provider))["result"]=="OK"
    usage = store.execution_evidence("planner")["usage"]
    assert usage["input_tokens"] == 11 and usage["output_tokens"] == 0
    assert usage["output_samples"] == 1 and usage["output_us"] == usage["wall_us"]


def test_retention_and_partial_coverage_are_independent_of_task_state(setup):
    store, _, task = setup
    with closing(store.connect()) as db, db:
        db.executemany("INSERT INTO agent_inference_usage VALUES(NULL,?,1000,NULL,?)",
                       [(task, 10)] + [(task, None)] * (agent_usage.RETENTION-1))
    with patch.object(agent_usage, "monotonic_ns", side_effect=[0, 2000000]):
        with agent_usage.measure(store, task, 512) as observe:
            observe(0, 4)
    usage = store.execution_evidence("planner")["usage"]
    assert usage["calls"] == 2000 and usage["wall_us"] == 2001000
    assert usage["input_tokens"] == 0 and usage["output_tokens"] == 4
    assert usage["output_us"] == 2000 and usage["output_samples"] == 1


def test_storage_failure_does_not_mask_cancellation(setup, caplog):
    store, _, task = setup
    with patch.object(store, "connect", side_effect=sqlite3.OperationalError("private path")):
        with pytest.raises(asyncio.CancelledError):
            with agent_usage.measure(store, task, 512):
                raise asyncio.CancelledError()
    assert "measurement unavailable" in caplog.text
    assert "private path" not in caplog.text


@pytest.mark.parametrize("broken", [True, False])
def test_upgrade_from_22_is_transactional_and_does_not_manufacture_history(setup, broken):
    store, _, task = setup
    store.close()
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("DROP TABLE agent_inference_usage")
        db.execute("UPDATE schema_version SET version=22")
        if broken:
            db.execute("CREATE TABLE agent_inference_usage (bad TEXT)")
    if broken:
        with pytest.raises(ValueError, match="agent_inference_usage"):
            initialize_schema(store.path)
    else:
        initialize_schema(store.path)
        check_schema(store.path)
        assert AgentTasks(store.path).execution_evidence("planner")["usage"] is None
    with closing(sqlite3.connect(store.path)) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone()[0] == (22 if broken else SCHEMA_VERSION)
        assert db.execute("SELECT id,state FROM agent_tasks").fetchone() == (task, "queued")
