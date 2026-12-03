import asyncio
import json
import sqlite3
from threading import RLock
from types import SimpleNamespace

import httpx
import pytest

from nexus import model_router_runtime as runtime


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.denied = set()

    def require(self, action):
        if action in self.denied:
            raise PermissionError(action)

    def status(self):
        return {"stopped": False}


def profile(name, digest, quality):
    return dict(name=name, digest=digest, tasks=["chat", "embedding"],
                context_tokens=4096, quantization="Q4", device="cpu",
                ram_mib=512, vram_mib=0, quality=quality, latency=4)


class FakeProvider:
    provider_id = "localai"
    def __init__(self, g, profiles):
        self.guardian = g
        self.rows = [{"name": p["name"], "digest": p["digest"]} for p in profiles]
        self.calls = []
        self.failure = "retry"

    async def installed(self):
        return self.rows

    async def generate(self, name, prompt, context, output):
        self.calls.append(name)
        if name == "best":
            if self.failure == "revoke":
                self.guardian.epoch += 1
                raise httpx.ConnectError("revoked")
            if self.failure == "invalid":
                raise ValueError("malformed output")
            raise httpx.ConnectError("unavailable")
        return {"text": "ok", "effective_context": context}

    async def embed(self, name, text, context):
        self.calls.append(name)
        return [0.5, -0.25]


@pytest.fixture
def env(monkeypatch, tmp_path):
    g = Guardian()
    profiles = [profile("best", "a"*64, 5), profile("small", "b"*64, 2)]
    catalog = SimpleNamespace(list=lambda guardian: [{"profile": p} for p in profiles])
    provider = FakeProvider(g, profiles)
    monkeypatch.setattr(runtime, "snapshot", lambda root: {"ram": {"available": 4096*1024**2}})
    monkeypatch.setattr(runtime, "gpu_snapshot", lambda: [])
    monkeypatch.setattr(runtime, "generation", asyncio.Semaphore(1))
    return g, catalog, tmp_path, provider


def generate(env, attempts=2):
    g, catalog, root, provider = env
    return asyncio.run(runtime.generate_local(
        g, catalog, root, "prompt", "chat", 2048, 128, "balanced", attempts, provider))


def test_fallback_and_metrics(env):
    result = generate(env)
    assert result["identity"] == "small@" + "b"*64
    assert result["provider"] == "localai"
    assert [a["outcome"] for a in result["attempts"]] == ["provider_unavailable", "completed"]
    assert result["elapsed_ms"] >= 0
    assert env[3].calls == ["best", "small"]


def test_fallback_disabled(env):
    with pytest.raises(RuntimeError):
        generate(env, 1)
    assert env[3].calls == ["best"]


@pytest.mark.parametrize("failure,error", [("revoke", PermissionError), ("invalid", ValueError)])
def test_no_fallback_after_revocation_or_invalid_output(env, failure, error):
    env[3].failure = failure
    with pytest.raises(error):
        generate(env)
    assert env[3].calls == ["best"]


def test_embedding_identity_and_space(env):
    g, catalog, root, provider = env
    def embed(digest, dimensions):
        return asyncio.run(runtime.embed_local(
            g, catalog, root, "small", digest, "text", 2048, dimensions, provider))
    result = embed("b"*64, 2)
    assert result["space"] == "localai:embed:v1:small@" + "b"*64 + ":2"
    assert result["embedding"] == [0.5, -0.25]
    with pytest.raises(ValueError):
        embed("a"*64, 2)
    with pytest.raises(ValueError):
        embed("b"*64, 3)
    assert provider.calls == ["small", "small"]
    g.denied.add("models.embed")
    with pytest.raises(PermissionError):
        embed("b"*64, 2)



@pytest.mark.parametrize("operation", ["generate", "embed"])
def test_ollama_runtime_rejects_remote_metadata_before_payload(monkeypatch, operation):
    calls = []
    def handler(request):
        calls.append(request.url.path)
        assert request.url.path == "/api/show"
        assert json.loads(request.content) == {"model":"alias"}
        return httpx.Response(200, json={"remote_model":"remote"})
    monkeypatch.setattr(runtime, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    provider = runtime.OllamaProvider()
    with pytest.raises(PermissionError):
        if operation == "generate":
            asyncio.run(provider.generate("alias","private prompt",2048,128))
        else:
            asyncio.run(provider.embed("alias","private text",2048))
    assert calls == ["/api/show"]


@pytest.mark.parametrize("operation", ["generate", "embed"])
def test_ollama_runtime_uses_local_bounded_contract(monkeypatch, operation):
    calls = []
    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/api/show":
            return httpx.Response(200,json={"capabilities":["completion","embedding"]})
        body = json.loads(request.content)
        assert body["model"]=="local" and body["keep_alive"]==0
        if operation=="generate":
            assert request.url.path=="/api/chat" and body["stream"] is False
            return httpx.Response(200,json={"model":"local","done":True,"message":{"content":"ok"}})
        assert request.url.path=="/api/embed" and body["truncate"] is False
        return httpx.Response(200,json={"model":"local","embeddings":[[0.1,0.2]]})
    monkeypatch.setattr(runtime,"client",lambda:httpx.AsyncClient(
        base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    provider=runtime.OllamaProvider()
    if operation=="generate":
        assert asyncio.run(provider.generate("local","hello",2048,128))["text"]=="ok"
    else:
        assert asyncio.run(provider.embed("local","hello",2048))==[0.1,0.2]
    assert calls==["/api/show","/api/chat" if operation=="generate" else "/api/embed"]


def test_runtime_respects_interactive_preparation(env):
    from nexus import intelligence
    from threading import Event
    from uuid import uuid4
    request=uuid4()
    intelligence.active_generations[request]=Event()
    try:
        with pytest.raises(RuntimeError,match="Inference busy"):
            generate(env)
        assert env[3].calls==[]
        assert not runtime.generation.locked()
    finally:
        intelligence.active_generations.pop(request,None)
