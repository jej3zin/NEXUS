"""Explicitly requested local benchmark using the existing generation semaphore."""
import asyncio
import json

from nexus.intelligence import client, generation, supports_local_attachment
from nexus.model_providers import OllamaCatalog
from nexus.resources import snapshot
from nexus.specialist_evaluation import FIXTURES, score, record


async def compare(store, guardian, agent, baseline, candidate):
    if agent not in FIXTURES or baseline == candidate:
        raise ValueError("Select two distinct local models and an implemented specialist")
    for action in ("agents.read", "agents.run", "agents.write", "models.read", "chat.generate"):
        guardian.require(action)
    epoch = guardian.epoch
    observed = store.controls.profile(agent)
    profile, ticket = observed["profile"], observed["revision"]
    if profile["model"] is not None:
        raise PermissionError("Fixed model profile does not allow comparison")
    if generation.locked():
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
            return await pending
        finally:
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)

    async def identities():
        rows = await OllamaCatalog().installed()
        selected = {row["name"]: {"name": row["name"], "digest": row["digest"]}
                    for row in rows if row["name"] in (baseline, candidate)}
        if set(selected) != {baseline, candidate}:
            raise ValueError("Model not installed")
        for name in selected:
            if not await supports_local_attachment(name, image=False):
                raise PermissionError("Remote model denied")
        if selected[baseline]["digest"] == selected[candidate]["digest"]:
            raise ValueError("Models resolve to the same digest")
        return selected

    options = {"num_predict": min(64, profile["output_tokens"]),
               "num_ctx": profile["context_tokens"], "num_thread": profile["cpu_threads"],
               "temperature": 0, "seed": 42}

    async def answer(c, model, question):
        guardian.require("chat.generate")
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
        value = json.loads(data)["message"]
        if value.get("tool_calls"):
            return ""
        return value.get("content", "")

    async with asyncio.timeout(profile["timeout_seconds"]):
        async with generation:
            check()
            initial = await bounded(identities())
            answers = {baseline: [], candidate: []}
            async with client() as c:
                for i, (question, _) in enumerate(FIXTURES[agent]):
                    # Alternate order to limit consistent first-model bias.
                    for model in ((baseline, candidate) if i % 2 == 0 else (candidate, baseline)):
                        check()
                        answers[model].append(await bounded(answer(c, model, question)))
            if await bounded(identities()) != initial:
                raise PermissionError("Model identity changed")
            check()
            return record(store, guardian, agent, ticket, epoch, initial[baseline], initial[candidate],
                          options, score(agent, answers[baseline]), score(agent, answers[candidate]))
