"""Explicitly requested local benchmark using the existing generation semaphore."""
import asyncio
import json
from dataclasses import dataclass
from time import monotonic_ns
from nexus.benchmark_metrics import sample, distribution
from typing import Callable

from nexus.resources import snapshot
from nexus.agent_budget import (BudgetDenied, GenerationBusy, audit_budget, budget_timeout,
                                specialist_slot, specialist_threads)
from nexus.intelligence import background_busy
from nexus.specialist_evaluation import SUITE, fixtures_for, score, record


@dataclass(frozen=True)
class Provider:
    client: Callable
    generation: asyncio.Semaphore
    installed: Callable
    supports_local: Callable


def local_provider():
    from nexus.intelligence import client, generation, supports_local_attachment
    from nexus.model_providers import OllamaCatalog
    return Provider(client, generation, OllamaCatalog().installed, supports_local_attachment)


async def compare(store, guardian, agent, baseline, candidate, *, provider=None, suite=SUITE):
    with audit_budget(guardian, "comparison"):
        return await _compare(store, guardian, agent, baseline, candidate, provider, suite)


async def _compare(store, guardian, agent, baseline, candidate, provider, suite):
    fixtures = fixtures_for(agent, suite)
    if baseline == candidate:
        raise ValueError("Select two distinct local models and an implemented specialist")
    for action in ("agents.read", "agents.run", "agents.write", "models.read", "chat.generate"):
        guardian.require(action)
    epoch = guardian.epoch
    observed = store.controls.profile(agent)
    profile, ticket = observed["profile"], observed["revision"]
    if profile["model"] is not None:
        raise PermissionError("Fixed model profile does not allow comparison")
    provider = provider if provider is not None else local_provider()
    if background_busy(provider.generation):
        raise GenerationBusy()
    if store.controls.ticket(agent) != ticket:
        raise PermissionError("Profile changed")

    def check():
        check_slot(profile)
        if guardian.epoch != epoch or guardian.status()["stopped"] or store.controls.ticket(agent) != ticket:
            raise PermissionError("Benchmark revoked")
        if specialist_threads(snapshot(store.path.parent), profile) < options["num_thread"]:
            raise BudgetDenied("cpu", "Specialist CPU budget changed")

    async def bounded(awaitable):
        pending = asyncio.ensure_future(awaitable)
        try:
            while not pending.done():
                await asyncio.wait({pending}, timeout=0.25)
                check()
            value = await pending
            check()
            return value
        finally:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)

    async def identities():
        guardian.require("models.read")
        rows = await provider.installed()
        selected = {row["name"]: {"name": row["name"], "digest": row["digest"]}
                    for row in rows if row["name"] in (baseline, candidate)}
        if set(selected) != {baseline, candidate}:
            raise ValueError("Model not installed")
        for name in selected:
            check()
            if name.endswith((":cloud", "-cloud")) or not await provider.supports_local(name, image=False):
                raise PermissionError("Remote model denied")
        if selected[baseline]["digest"] == selected[candidate]["digest"]:
            raise ValueError("Models resolve to the same digest")
        return selected

    options = {"num_predict": min(64, profile["output_tokens"]),
               "num_ctx": profile["context_tokens"], "num_thread": specialist_threads(snapshot(store.path.parent), profile),
               "temperature": 0, "seed": 42}

    async def answer(c, model, question):
        check()
        guardian.require("chat.generate")
        started = monotonic_ns()
        async with c.stream("POST", "/api/chat", json={
            "model": model, "stream": False, "keep_alive": 0, "options": options,
            "messages": [{"role": "system", "content": "NEXUS synthetic specialist test. Follow the exact answer format. No tools."},
                         {"role": "user", "content": question}], "tools": [],
        }) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=4096):
                data.extend(chunk)
                if len(data) > 65536:
                    raise ValueError("Benchmark response too large")
        document = json.loads(data)
        if document.get("done") is not True or document.get("done_reason", "stop") != "stop":
            raise ValueError("Incomplete or truncated benchmark response")
        value = document["message"]
        if not isinstance(value, dict) or not isinstance(value.get("content"), str):
            raise ValueError("Invalid benchmark response")
        measurement = sample(
            document, monotonic_ns() - started
        )
        return (
            "" if value.get("tool_calls") else value["content"],
            measurement
        )

    with specialist_slot(store.path) as check_slot:
        async with budget_timeout(check_slot(profile)), provider.generation:
            check()
            initial = await bounded(identities())
            answers = {baseline: [], candidate: []}
            samples = {baseline: [], candidate: []}
            async with provider.client() as c:
                for i, (question, _) in enumerate(fixtures):
                    # Alternate order to limit consistent first-model bias.
                    for model in ((baseline, candidate) if i % 2 == 0 else (candidate, baseline)):
                        if await bounded(identities()) != initial:
                            raise PermissionError("Model identity changed")
                        content, measurement = await bounded(
                            answer(c, model, question)
                        )
                        answers[model].append(content)
                        samples[model].append(measurement)
            if await bounded(identities()) != initial:
                raise PermissionError("Model identity changed")
            check()
            return record(store, guardian, agent, ticket, epoch, initial[baseline], initial[candidate],
                          options, score(agent, answers[baseline], suite=suite),
                          score(agent, answers[candidate], suite=suite),
                          suite=suite,
                          metrics={
                              "version": 1,
                              "baseline": distribution(samples[baseline]),
                              "candidate": distribution(samples[candidate]),
                          })
