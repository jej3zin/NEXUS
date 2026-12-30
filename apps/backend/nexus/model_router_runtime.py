"""Bounded local inference, explicit fallback and isolated embedding spaces."""
import asyncio
import json
import math
from time import monotonic
from typing import Protocol

import httpx

from nexus.intelligence import client, generation, background_busy, local_model_info
from nexus.model_providers import OllamaCatalog
from nexus.ollama_metrics import record
from nexus.model_router import hardware_budget, identity, resource_rejection, route
from nexus.resources import snapshot, gpu_snapshot
from nexus.guardian import Decision


class Provider(Protocol):
    async def installed(self) -> list[dict]: ...
    async def generate(self, name: str, prompt: str, context: int, output: int) -> dict: ...
    async def embed(self, name: str, text: str, context: int) -> list[float]: ...


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


RESPONSE_CODES=frozenset({"incomplete_or_mismatched","output_budget_exhausted","unexpected_tool_request","empty_final_text","invalid_final_text","context_mismatch"})

class InferenceResponseError(ValueError):
    """Allowlisted diagnostics; never include prompts, model text or secrets."""
    def __init__(self, code):
        if code not in RESPONSE_CODES:
            raise ValueError("Invalid diagnostic code")
        self.code=code
        super().__init__(code)


class OllamaProvider(OllamaCatalog):
    provider_id = "ollama"

    async def _post(self, endpoint, payload):
        if endpoint not in ("/api/chat", "/api/embed"):
            raise ValueError("Unsupported inference endpoint")
        async with client() as c:
            if await local_model_info(c, payload["model"]) is None:
                raise PermissionError("A local inference model is required")
            async with c.stream("POST", endpoint, json=payload) as response:
                response.raise_for_status()
                raw = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=4096):
                    raw.extend(chunk)
                    if len(raw) > 1048576:
                        raise ValueError("Inference response too large")
        value = json.loads(raw, object_pairs_hook=unique_object)
        if not isinstance(value, dict) or value.get("error"):
            raise ValueError("Invalid local inference response")
        return value

    async def generate(self, name, prompt, context, output):
        return await self._generate(name, prompt, context, output)

    async def generate_developer_edits(self, name, prompt, context, output):
        # Fixed internal contract; no caller-supplied arbitrary schema.
        schema = {"type": "object", "additionalProperties": False,
                  "required": ["edits"], "properties": {"edits": {
                      "type": "array", "minItems": 0, "maxItems": 2,
                      "items": {"type": "object", "additionalProperties": False,
                                "required": ["path", "old", "new"],
                                "properties": {key: {"type": "string"}
                                               for key in ("path", "old", "new")}}}}}
        result = await self._generate(name, prompt, context, output, schema=schema)
        if not result["text"].lstrip().startswith("{"):
            raise ValueError("Expected structured Developer model output")
        return result

    async def generate_developer_lines(self, name, prompt, context, output):
        """Fixed local-only single-line edit contract; no arbitrary schema."""
        schema = {"type":"object","additionalProperties":False,"required":["edits"],
                  "properties":{"edits":{"type":"array","minItems":0,"maxItems":2,
                    "items":{"type":"object","additionalProperties":False,
                             "required":["path","line","new"],
                             "properties":{"path":{"type":"string"},
                                           "line":{"type":"integer","minimum":1},
                                           "new":{"type":"string"}}}}}}
        result = await self._generate(name,prompt,context,output,schema=schema)
        if not result["text"].lstrip().startswith("{"):
            raise ValueError("Expected structured Developer model output")
        return result

    async def generate_developer_target(self, name, prompt, context, output):
        # One already reviewed line; the model supplies only its replacement body.
        schema={"type":"object","additionalProperties":False,"required":["new"],
                "properties":{"new":{"type":"string"}}}
        result=await self._generate(name,prompt,context,output,schema=schema)
        if not result["text"].lstrip().startswith("{"):
            raise ValueError("Expected structured Developer model output")
        return result

    async def _generate(self, name, prompt, context, output, *, schema=None):
        started=monotonic()
        record("generate","start",started,output_budget=output)
        try:
            value = await self._post("/api/chat", {
                "model": name, "stream": False, "keep_alive": 0, "think": False,
                "messages": [{"role": "user", "content": prompt}],
                "options": {"num_ctx": context, "num_predict": output,"temperature":0},
                **({"format": schema} if schema is not None else {}),
            })
            record("generate","response",started,output_budget=output,envelope=value)
        finally:
            record("generate","end",started,output_budget=output)
        if value.get("done") is not True or value.get("model") not in (None, name):
            raise InferenceResponseError("incomplete_or_mismatched")
        if value.get("done_reason")=="length":
            raise InferenceResponseError("output_budget_exhausted")
        message = value.get("message")
        if not isinstance(message, dict) or message.get("tool_calls"):
            raise InferenceResponseError("unexpected_tool_request")
        text = message.get("content")
        if not isinstance(text,str) or len(text)>65536:
            raise InferenceResponseError("invalid_final_text")
        if not text.strip():
            raise InferenceResponseError("empty_final_text")
        effective = value.get("context_length")
        if effective is not None and (type(effective) is not int or effective != context):
            raise InferenceResponseError("context_mismatch")
        return {"text": text, "effective_context": effective}

    async def embed(self, name, text, context):
        value = await self._post("/api/embed", {
            "model": name, "input": text, "truncate": False, "keep_alive": 0,
            "options": {"num_ctx": context},
        })
        if value.get("model") not in (None, name):
            raise ValueError("Mismatched embedding model")
        vectors = value.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != 1:
            raise ValueError("Expected exactly one embedding")
        vector = vectors[0]
        if not isinstance(vector, list) or not 1 <= len(vector) <= 16384:
            raise ValueError("Invalid embedding dimensions")
        if any(type(x) not in (int, float) or abs(x) > 1e10 or not math.isfinite(x) for x in vector):
            raise ValueError("Invalid embedding values")
        return vector


def check(g, epoch, action):
    with g.lock:
        if g.epoch != epoch or g.status()["stopped"]:
            raise PermissionError("Inference revoked")
        for permission in ("models.read", "resources.read", action):
            g.require(permission)


async def guarded(g, epoch, action, operation):
    """Cancel local HTTP work on revocation; never return revoked output."""
    check(g, epoch, action)
    pending = asyncio.create_task(operation())
    try:
        while not pending.done():
            await asyncio.wait({pending}, timeout=0.1)
            if g.epoch != epoch or g.status()["stopped"]:
                raise PermissionError("Inference revoked")
            # Policy changes need not advance the stop/resume epoch. Check
            # the current policy without writing successful audit rows at 10 Hz.
            with g.lock:
                policy = getattr(g, "policy", None)
                if policy is None:
                    check(g, epoch, action)
                elif any(policy.evaluate(permission) != Decision.ALLOW
                         for permission in ("models.read", "resources.read", action)):
                    check(g, epoch, action)
                    raise PermissionError("Inference policy revoked")
        check(g, epoch, action)
        return pending.result()
    finally:
        if not pending.done():
            pending.cancel()
        await asyncio.gather(pending, return_exceptions=True)


async def candidates(g, catalog, root, provider, epoch, action, task, context,
                     preference, pinned=None):
    installed = await guarded(g, epoch, action, provider.installed)
    with g.lock:
        check(g, epoch, action)
        profiles = [row["profile"] for row in catalog.list(g)]
        if pinned is not None:
            profiles = [p for p in profiles if identity(p["name"], p["digest"]) == pinned]
        budget = hardware_budget(snapshot(root), gpu_snapshot())
        result = route(profiles, installed, budget, task, context, preference)
        return ([result["selected"]] + result["alternatives"]) if result["selected"] else []


def retryable(error):
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in (429, 502, 503, 504)
    return isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout))


async def generate_local(g, catalog, root, prompt, task, context, output,
                         preference, max_attempts, provider=None, pinned=None, *, response_contract=None, knowledge_store=None):
    if knowledge_store is not None and (response_contract is not None or task not in {"chat", "reasoning"}):
        raise ValueError("Knowledge context not supported for this inference contract")
    if response_contract is not None and (response_contract not in {"developer-edits-v1","developer-lines-v1","developer-target-line-v1"}
            or provider is not None or task != "coding" or pinned is None or max_attempts != 1):
        raise ValueError("Unsupported structured inference contract")
    provider = provider if provider is not None else OllamaProvider()
    generate = (provider.generate_developer_target if response_contract=="developer-target-line-v1"
                else provider.generate_developer_lines if response_contract=="developer-lines-v1"
                else provider.generate_developer_edits if response_contract else provider.generate)
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt)>16000 or type(context) is not int or not 256<=context<=1048576 or type(output) is not int or not 1<=output<=1024 or output>=context:
        raise ValueError("Invalid inference input")
    if type(max_attempts) is not int or not 1 <= max_attempts <= 3 or (pinned is not None and max_attempts != 1):
        raise ValueError("Invalid fallback budget")
    if background_busy(generation):
        raise RuntimeError("Inference busy")
    epoch = g.epoch
    action = "chat.generate"
    async with generation, asyncio.timeout(180):
        knowledge_info = None
        if knowledge_store is not None:
            from nexus import knowledge_router_context as knowledge
            check(g, epoch, action)
            prompt, knowledge_info = knowledge.prepare(knowledge_store, g, epoch, prompt, context, output)
        choices = await candidates(g, catalog, root, provider, epoch, action, task, context, preference, pinned)
        attempts = []
        for candidate in choices[:max_attempts]:
            ident = candidate["identity"]
            live = await candidates(g, catalog, root, provider, epoch, action, task, context, preference, ident)
            if not live:
                attempts.append({"identity": ident, "outcome": "no_longer_admitted"})
                continue
            before_sample = snapshot(root)
            before = before_sample.get("ram")
            gpu_before = gpu_snapshot()
            # Use the final samples already collected for metrics. Capacity can
            # have changed since the pinned profile was revalidated; do not
            # launch on a known-insufficient budget or add another GPU probe.
            if resource_rejection(live[0]["profile"], hardware_budget(before_sample, gpu_before)) is not None:
                attempts.append({"identity": ident, "outcome": "no_longer_admitted"})
                continue
            start = monotonic()
            try:
                operation = lambda: generate(live[0]["profile"]["name"], prompt, context, output)
                if knowledge_store is not None:
                    result = await guarded(g, epoch, action, lambda: knowledge.guarded(g, epoch, operation))
                else:
                    result = await guarded(g, epoch, action, operation)
            except httpx.HTTPError as error:
                check(g, epoch, action)
                if not retryable(error):
                    raise
                attempts.append({"identity": ident, "outcome": "provider_unavailable"})
                continue
            elapsed = round((monotonic() - start) * 1000, 2)
            if not await candidates(g, catalog, root, provider, epoch, action, task, context, preference, ident):
                raise ValueError("Model changed during inference")
            attempts.append({"identity": ident, "outcome": "completed", "elapsed_ms": elapsed})
            after = snapshot(root).get("ram")
            gpu_after = gpu_snapshot()
            check(g, epoch, action)
            if knowledge_store is not None:
                knowledge.check(g, epoch)
                result = {**result, "knowledge_context": knowledge_info}
            return {**result, "system_resources": {"ram_before": before, "ram_after": after, "gpu_before": gpu_before, "gpu_after": gpu_after, "peak_measured": False}, "identity": ident, "attempts": attempts,
                    "elapsed_ms": elapsed, "provider": getattr(provider, "provider_id", "ollama"), "estimates_only": True}
        raise RuntimeError("No admitted inference candidate completed")


async def embed_local(g, catalog, root, name, digest, text, context,
                      expected_dimensions=None, provider=None):
    """Never substitute a model: vectors from distinct spaces cannot be merged."""
    provider = provider if provider is not None else OllamaProvider()
    ident = identity(name, digest)
    if not isinstance(text, str) or not text.strip() or len(text)>16000 or type(context) is not int or not 256<=context<=1048576 or (expected_dimensions is not None and (type(expected_dimensions) is not int or not 1<=expected_dimensions<=16384)):
        raise ValueError("Invalid embedding input")
    epoch = g.epoch
    action = "models.embed"
    if background_busy(generation):
        raise RuntimeError("Inference busy")
    async with generation, asyncio.timeout(90):
        live = await candidates(g, catalog, root, provider, epoch, action,
                                "embedding", context, "balanced", ident)
        if not live:
            raise ValueError("Embedding identity unavailable")
        start = monotonic()
        vector = await guarded(g, epoch, action, lambda: provider.embed(name, text, context))
        if not await candidates(g, catalog, root, provider, epoch, action, "embedding", context, "balanced", ident):
            raise ValueError("Model changed during embedding")
        if not isinstance(vector, list) or not 1<=len(vector)<=16384 or any(type(x) not in (int,float) or abs(x)>1e10 or not math.isfinite(x) for x in vector):
            raise ValueError("Invalid embedding values")
        dimensions = len(vector)
        if expected_dimensions is not None and dimensions != expected_dimensions:
            raise ValueError("Embedding dimensions changed")
        check(g, epoch, action)
        return {"embedding": vector, "identity": ident, "dimensions": dimensions,
                "provider": getattr(provider, "provider_id", "ollama"),
                "space": getattr(provider, "provider_id", "ollama") + ":embed:v1:" + ident + ":" + str(dimensions),
                "elapsed_ms": round((monotonic() - start) * 1000, 2)}
