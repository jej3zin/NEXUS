"""Linux process, SQLite and Guardian tests. Only inference and telemetry are simulated."""
import asyncio
import json
import multiprocessing
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from nexus import agent_planning as planning
from nexus.agent_budget import GenerationBusy, inference_slot, specialist_threads
from nexus.agent_controls import DEFAULT_PROFILE
from nexus.agents import AgentTasks
from nexus.guardian import Policy, RuntimeGuardian
from nexus.model_router import hardware_budget, resource_rejection
from nexus.specialist_benchmark import compare


MIB = 1024**2
ACTIONS = frozenset({"agents.read","agents.write","agents.run","models.read","chat.generate"})
SAMPLE = {"effective_ram":{"available": 1536 * MIB}, "cpu":{"effective_logical": 1.75}}


def _worker(db, channel):
    store = AgentTasks(db)
    guardian = RuntimeGuardian(db, Policy(ACTIONS))
    task = store.submit("reviewer", "First")["id"]

    async def models():
        channel.send(task)
        if not channel.poll(30):
            raise RuntimeError("Lost test supervisor")
        channel.recv()
        return ["local"]

    def handler(request):
        return httpx.Response(200, json={"message":{"content":"OK"}})

    with patch.object(planning, "snapshot", return_value=SAMPLE), \
         patch.object(planning, "models", models), \
         patch.object(planning, "supports_local_attachment", AsyncMock(return_value=True)), \
         patch.object(planning, "client", lambda: httpx.AsyncClient(
             base_url="http://fixture",transport=httpx.MockTransport(handler))):
        result = asyncio.run(planning.execute(store, None, guardian, task, "local"))
        channel.send(result["state"])
    store.close()


@pytest.mark.parametrize("crash", [False, True])
def test_independent_worker_cannot_start_another_model(tmp_path, crash):
    db = tmp_path / "db"
    db.touch()
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    worker = ctx.Process(target=_worker, args=(db, child))
    worker.start()
    child.close()
    try:
        assert parent.poll(20)
        first = parent.recv()
        peer = AgentTasks(db)
        guardian = RuntimeGuardian(db, Policy(ACTIONS))
        queued = peer.submit("planner", "Other")["id"]
        with patch.object(planning, "snapshot", return_value=SAMPLE), patch.object(planning, "models") as probe:
            with pytest.raises(GenerationBusy):
                asyncio.run(planning.execute(peer, None, guardian, queued, "local"))
            probe.assert_not_called()
        with patch("nexus.specialist_benchmark.snapshot", return_value=SAMPLE):
            with pytest.raises(GenerationBusy):
                asyncio.run(compare(peer, guardian, "planner", "a", "b"))
        assert peer.get(first)["state"] == "running"
        assert peer.get(queued)["state"] == "queued"
        assert peer.cancel(queued)
        if crash:
            worker.kill()
        else:
            parent.send("continue")
            assert parent.poll(15) and parent.recv() == "completed"
        worker.join(10)
        assert worker.exitcode is not None
        assert peer.recover_abandoned() == int(crash)
        with inference_slot(db) as check:
            check()
    finally:
        if worker.is_alive():
            worker.kill()
        worker.join(10)
        parent.close()


@pytest.mark.parametrize("cores", [None, 0.5, 0, True, float("nan"), float("inf")])
def test_unusable_cpu(cores):
    with pytest.raises(PermissionError):
        specialist_threads({**SAMPLE, "cpu":{"effective_logical": cores}}, DEFAULT_PROFILE)


def test_reviewed_model_and_specialist_margins_must_fit_together():
    model = {"device":"gpu", "ram_mib":512, "vram_mib":2048}
    gpu = {"total_mib":4096,"used_mib":1792}
    def reason(sample, devices):
        return resource_rejection(model, hardware_budget(sample, devices, reserve_ram_mib=1024))
    assert reason(SAMPLE, [gpu]) is None
    assert reason({"effective_ram":{"available":1536*MIB-1}}, [gpu]) == "ram"
    assert reason(SAMPLE, []) == "vram"
    assert reason(SAMPLE, [{**gpu,"used_mib":1793}]*2) == "vram"
    assert hardware_budget(SAMPLE, [], reserve_ram_mib=0)["ram_mib"] == 1024


@pytest.mark.parametrize("mode", ["complete","ram","timeout","replace","cancel"])
def test_bound_threads_and_revalidate_before_publication(tmp_path, monkeypatch, mode):
    db = tmp_path / "db"
    db.touch()
    store = AgentTasks(db)
    guardian = RuntimeGuardian(db, Policy(ACTIONS))
    task = store.submit("planner", "Plan")["id"]
    sample = dict(SAMPLE)
    monkeypatch.setattr(planning, "snapshot", lambda _: sample)
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "supports_local_attachment", AsyncMock(return_value=True))
    calls = []

    def handler(request):
        calls.append(json.loads(request.content)["options"]["num_thread"])
        if mode == "ram":
            sample["effective_ram"] = None
        if mode == "replace":
            path = db.with_name("db.specialist-inference")
            path.rename(tmp_path / "old")
            path.touch(mode=0o600)
        if mode == "timeout":
            loop = asyncio.get_running_loop()
            now = loop.time()
            monkeypatch.setattr(loop, "time", lambda: now + 121)
        if mode == "cancel":
            raise asyncio.CancelledError()
        return httpx.Response(200, json={"message":{"content":"OK"}})

    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://fixture", transport=httpx.MockTransport(handler)))
    run = planning.execute(store, None, guardian, task, "local")
    if mode == "complete":
        assert asyncio.run(run)["result"] == "OK"
    else:
        with pytest.raises({"timeout": TimeoutError, "cancel": asyncio.CancelledError}.get(mode, PermissionError)):
            asyncio.run(run)
        assert store.get(task)["result"] is None
        assert store.get(task)["state"] == "failed"
    assert calls == [1]
    with inference_slot(db) as check:
        check()
    with pytest.raises(PermissionError):
        check()


@pytest.mark.parametrize("mode", ["low_ram", "lost_vram", "fits"])
def test_reviewed_model_rechecked_before_each_call(tmp_path, monkeypatch, mode):
    from types import SimpleNamespace
    from nexus import model_router_execution as router

    path = tmp_path / "nexus.db"
    path.touch()
    store = AgentTasks(path)
    guardian = RuntimeGuardian(path, Policy(ACTIONS | {"resources.read"}))
    store.controls.configure("planner", {**DEFAULT_PROFILE,"minimum_available_ram_mib":1024}, 0)
    task = store.submit("planner", "Review")["id"]
    model = {"name":"local","digest":"a"*64,"tasks":["planning"],"context_tokens":4096,
             "quantization":"test","device":"gpu","ram_mib":512,"vram_mib":2048,"quality":2,"latency":2}
    catalog = SimpleNamespace(list=lambda _: [{"profile":model}])
    sample = SAMPLE if mode != "low_ram" else {"effective_ram":{"available":1536*MIB-1},
                                               "cpu": SAMPLE["cpu"]}
    gpu = [{"total_mib":4096, "used_mib":1792}]
    devices = iter([gpu, [] if mode == "lost_vram" else gpu, gpu])
    provider = SimpleNamespace(
        installed=AsyncMock(return_value=[{"name":"local", "digest":"a"*64}]),
        complete_messages=AsyncMock(return_value={"content":"Done"}))
    monkeypatch.setattr(planning, "snapshot", lambda _: sample)
    monkeypatch.setattr(router, "snapshot", lambda _: sample)
    monkeypatch.setattr(router, "gpu_snapshot", lambda: next(devices))
    execution = planning.execute(store, None, guardian, task, None, catalog=catalog, provider=provider)
    if mode == "fits":
        assert asyncio.run(execution)["result"] == "Done"
        provider.complete_messages.assert_awaited_once()
    else:
        with pytest.raises(ValueError, match="No admitted"):
            asyncio.run(execution)
        provider.complete_messages.assert_not_awaited()
        expected = "ram" if mode == "low_ram" else "vram"
        assert [e["action"] for e in guardian.audit(decision="deny")] == ["agents.budget.plan."+expected]
        assert store.get(task)["result"] is None


@pytest.mark.parametrize("reason", ["ram", "cpu", "busy", "policy"])
def test_audit_uses_fixed_codes_on_independent_guardian(tmp_path, monkeypatch, reason):
    db = tmp_path / "private.db"
    security = tmp_path / "guardian.db"
    db.touch()
    security.touch()
    store = AgentTasks(db)
    guardian = RuntimeGuardian(security, Policy(ACTIONS))
    task = store.submit("planner", "Private prompt")["id"]
    sample = dict(SAMPLE)
    if reason == "ram":
        sample["effective_ram"] = None
    if reason == "cpu":
        sample["cpu"] = {"effective_logical": None}
    if reason == "policy":
        guardian.policy = Policy(ACTIONS - {"agents.run"})
    monkeypatch.setattr(planning, "snapshot", lambda _: sample)
    run = planning.execute(store, None, guardian, task, "secret:model")
    if reason == "busy":
        with inference_slot(db, chat=True), pytest.raises(GenerationBusy):
            asyncio.run(run)
    else:
        with pytest.raises(PermissionError):
            asyncio.run(run)
    assert store.get(task)["state"] == "queued"
    reopened = RuntimeGuardian(security, Policy(ACTIONS))
    denied = reopened.audit(decision="deny")
    actions = [row["action"] for row in denied]
    assert actions == (["agents.run"] if reason == "policy" else ["agents.budget.plan."+reason])
    for secret in ("Private prompt", "secret:model", task, str(db)):
        assert secret not in json.dumps(denied)


def test_timer_distinguishes_provider_failure_and_expiration(tmp_path):
    from nexus.agent_budget import audit_budget, budget_timeout, BudgetExpired
    db = tmp_path / "db"
    db.touch()
    guardian = RuntimeGuardian(db, Policy(ACTIONS))

    async def scenario():
        loop = asyncio.get_running_loop()
        with pytest.raises(TimeoutError, match="simulated"):
            with audit_budget(guardian, "plan"):
                async with budget_timeout(loop.time()+30):
                    raise TimeoutError("simulated")
        assert not guardian.audit(decision="deny")
        with pytest.raises(BudgetExpired):
            with audit_budget(guardian, "plan"):
                async with budget_timeout(loop.time()):
                    await asyncio.sleep(0)
        assert [e["action"] for e in guardian.audit(decision="deny")] == ["agents.budget.plan.timeout"]

    asyncio.run(scenario())


def test_audit_failure_keeps_denial_and_sanitizes_warning(tmp_path, caplog):
    from nexus.agent_budget import audit_budget, BudgetDenied
    db = tmp_path / "db"
    db.touch()
    guardian = RuntimeGuardian(db, Policy(ACTIONS))
    with patch.object(guardian, "_audit", side_effect=OSError("private content")):
        with pytest.raises(BudgetDenied), audit_budget(guardian, "dot"):
            raise BudgetDenied("ram", "private request")
    assert "dot/ram" in caplog.text
    assert "private" not in caplog.text
