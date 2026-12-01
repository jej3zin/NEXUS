"""Explicitly requested local benchmark using the existing generation semaphore."""
import asyncio
import json
import platform
import re
from time import monotonic
from dataclasses import dataclass
from typing import Callable

from nexus.resources import snapshot
from nexus.specialist_evaluation import BOUNDED_SUITE, SUITE, SYSTEM_PROMPT, fixtures_for, score, record


@dataclass(frozen=True)
class Provider:
    client: Callable
    generation: asyncio.Semaphore
    installed: Callable
    supports_local: Callable
    version: Callable | None = None


def local_provider():
    from nexus.intelligence import client, generation, supports_local_attachment
    from nexus.model_providers import OllamaCatalog
    async def version():
        async with client() as connection:
            async with connection.stream("GET", "/api/version") as response:
                response.raise_for_status()
                data = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=1024):
                    data.extend(chunk)
                    if len(data) > 4096:
                        raise ValueError("Ollama version response too large")
        value = json.loads(data).get("version")
        if not isinstance(value, str) or not re.fullmatch(r"[0-9A-Za-z.+-]{1,80}", value):
            raise ValueError("Invalid Ollama version")
        return value

    return Provider(client, generation, OllamaCatalog().installed, supports_local_attachment, version)


async def compare(store, guardian, agent, baseline, candidate, *, provider=None, suite=SUITE):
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
    if provider.generation.locked():
        raise ValueError("Generation busy")
    if store.controls.ticket(agent) != ticket:
        raise PermissionError("Profile changed")

    def check():
        if guardian.epoch != epoch or guardian.status()["stopped"] or store.controls.ticket(agent) != ticket:
            raise PermissionError("Benchmark revoked")
        ram = snapshot(store.path.parent)["ram"]
        if ram is None or ram["available"] < profile["minimum_available_ram_mib"] * 1024**2:
            raise PermissionError("Insufficient RAM")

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
               "num_ctx": profile["context_tokens"], "num_thread": profile["cpu_threads"],
               "temperature": 0, "seed": 42}

    async def answer(c, model, question):
        check()
        guardian.require("chat.generate")
        async with c.stream("POST", "/api/chat", json={
            "model": model, "stream": False, "keep_alive": 0, "options": options,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": question}], "tools": [],
        }) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=4096):
                data.extend(chunk)
                if len(data) > 65536:
                    raise ValueError("Benchmark response too large")
        document = json.loads(data)
        if document.get("done") is not True:
            raise ValueError("Incomplete benchmark response")
        reason = document.get("done_reason", "stop")
        if reason != "stop" and not (suite == BOUNDED_SUITE and reason == "length"):
            raise ValueError("Truncated or invalid benchmark response")
        value = document["message"]
        if not isinstance(value, dict) or not isinstance(value.get("content"), str):
            raise ValueError("Invalid benchmark response")
        if reason == "length":
            return None
        if value.get("tool_calls"):
            return ""
        return value["content"]

    async with asyncio.timeout(profile["timeout_seconds"]):
        async with provider.generation:
            check()
            started = monotonic()
            engine = await bounded(provider.version()) if provider.version is not None else None
            initial = await bounded(identities())
            answers = {baseline: [], candidate: []}
            async with provider.client() as c:
                for i, (question, _) in enumerate(fixtures):
                    # Alternate order to limit consistent first-model bias.
                    for model in ((baseline, candidate) if i % 2 == 0 else (candidate, baseline)):
                        if await bounded(identities()) != initial:
                            raise PermissionError("Model identity changed")
                        answers[model].append(await bounded(answer(c, model, question)))
            if await bounded(identities()) != initial:
                raise PermissionError("Model identity changed")
            if provider.version is not None and await bounded(provider.version()) != engine:
                raise PermissionError("Provider version changed")
            check()
            methodology = {"provider": "ollama", "provider_version": engine,
                           "architecture": platform.machine(), "system": platform.system(),
                           "elapsed_ms": round((monotonic() - started) * 1000)} if engine else None
            budget_exhausted = {side: [answer is None for answer in answers[model]]
                                for side, model in (("baseline", baseline), ("candidate", candidate))}
            return record(store, guardian, agent, ticket, epoch, initial[baseline], initial[candidate],
                          options, score(agent, answers[baseline], suite=suite),
                          score(agent, answers[candidate], suite=suite), suite=suite, methodology=methodology,
                          budget_exhausted=budget_exhausted)
