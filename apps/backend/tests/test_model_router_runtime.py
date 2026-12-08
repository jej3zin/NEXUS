import asyncio
import json
import sqlite3
from threading import RLock
from types import SimpleNamespace

import httpx
import pytest

from nexus import model_router_runtime as runtime
from nexus.model_compatible import CompatibleProvider, read_manifest
from nexus.model_router import ModelCatalog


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
        assert "format" not in body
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


def test_catalog_namespaces(tmp_path):
    db = tmp_path / "nexus.db"
    sqlite3.connect(db).close()
    g = Guardian()
    p = profile("same", "a"*64, 3)
    installed = [{"name": "same", "digest": "a"*64}]
    ollama = ModelCatalog(db)
    llama = ModelCatalog(db, "llamacpp")
    localai = ModelCatalog(db, "localai")
    assert llama.save(g, p, installed, 0, True)["revision"] == 1
    assert not ollama.list(g) and not localai.list(g)
    ollama.save(g, p, installed, 0, True)
    llama.remove(g, p["name"], p["digest"], 1, True)
    assert len(ollama.list(g)) == 1
    assert not llama.list(g)
    assert llama.revisions(g)["same@" + "a"*64] == 2


def manifest(tmp_path, provider):
    path = tmp_path / ("model-" + provider + "-identities.json")
    path.write_text(json.dumps({"port": 8080, "models": {"local": "a"*64}}))
    path.chmod(0o600)
    return path


@pytest.mark.parametrize("provider", ["llamacpp", "localai"])
def test_compatible_contract(tmp_path, monkeypatch, provider):
    manifest(tmp_path, provider)
    adapter = CompatibleProvider(tmp_path, provider)
    async def request(method, endpoint, payload=None):
        if endpoint == "/v1/models":
            assert method == "GET"
            return {"data": [{"id": "local"}, {"id": "unreviewed"}]}
        assert method == "POST" and payload["model"] == "local"
        if endpoint == "/v1/chat/completions":
            assert payload["max_tokens"] == 64
            return {"model": "local", "choices": [{"finish_reason": "stop", "message": {"content": "ok"}}]}
        assert endpoint == "/v1/embeddings"
        return {"model": "local", "data": [{"index": 0, "embedding": [0.1, 0.2]}]}
    monkeypatch.setattr(adapter, "_request", request)
    assert asyncio.run(adapter.installed())[0]["digest"] == "a"*64
    assert len(asyncio.run(adapter.installed())) == 1
    assert asyncio.run(adapter.generate("local", "test", 2048, 64))["effective_context"] is None
    assert asyncio.run(adapter.embed("local", "test", 2048)) == [0.1, 0.2]
    with pytest.raises(ValueError):
        asyncio.run(adapter.generate("unreviewed", "test", 2048, 64))


def test_manifest_security(tmp_path):
    path = manifest(tmp_path, "llamacpp")
    adapter = CompatibleProvider(tmp_path, "llamacpp")
    path.write_text(json.dumps({"port": 8081, "models": {"local": "a"*64}}))
    with pytest.raises(ValueError):
        adapter._check_config()
    path.chmod(0o644)
    with pytest.raises(PermissionError):
        read_manifest(tmp_path, "llamacpp")
    path.unlink()
    path.symlink_to("/dev/null")
    with pytest.raises(OSError):
        read_manifest(tmp_path, "llamacpp")


def test_manifest_rejects_duplicate_identity(tmp_path):
    path = manifest(tmp_path, "llamacpp")
    path.write_text('{"port":8080,"models":{"local":"' + "a"*64 + '","local":"' + "b"*64 + '"}}')
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        read_manifest(tmp_path, "llamacpp")


@pytest.mark.parametrize("endpoint", ["http://127.0.0.1:8765/health", "/v1/models?extra=1", "/v1/other"])
def test_compatible_rejects_unlisted_endpoint(tmp_path, monkeypatch, endpoint):
    manifest(tmp_path, "localai")
    adapter = CompatibleProvider(tmp_path, "localai")
    def denied(*args, **kwargs):
        pytest.fail("HTTP client must not be constructed for rejected endpoint")
    monkeypatch.setattr(httpx, "AsyncClient", denied)
    with pytest.raises(ValueError, match="Unsupported provider endpoint"):
        asyncio.run(adapter._request("GET", endpoint))


def test_compatible_rejects_duplicate_tool_arguments(tmp_path, monkeypatch):
    manifest(tmp_path, "localai")
    adapter = CompatibleProvider(tmp_path, "localai")
    async def request(method, endpoint, payload=None):
        return {"model":"local", "choices":[{"finish_reason":"tool_calls","message":{"tool_calls":[
            {"type":"function","id":"call_1","function":{"name":"memory_search","arguments":'{"query":"one","query":"two"}'}}]}}]}
    monkeypatch.setattr(adapter, "_request", request)
    tools = [{"type":"function","function":{"name":"memory_search"}}]
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        asyncio.run(adapter.complete_messages("local", [{"role":"user","content":"hello"}], 64, tools))


@pytest.mark.parametrize("provider", ["llamacpp", "localai"])
@pytest.mark.parametrize("operation,expected_read", [
    ("catalog", 60), ("chat", 60), ("embedding", 60), ("structured", 150),
])
def test_compatible_read_budget_is_specific_to_structured_chat(tmp_path, monkeypatch, provider, operation, expected_read):
    manifest(tmp_path, provider)
    adapter = CompatibleProvider(tmp_path, provider)
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.host == "127.0.0.1"
        assert request.extensions["timeout"] == {
            "connect": 3, "read": expected_read, "write": 60, "pool": 60,
        }
        if operation == "catalog":
            assert request.method == "GET" and request.url.path == "/v1/models"
            return httpx.Response(200, json={"data": [{"id": "local"}]})
        body = json.loads(request.content)
        assert body["model"] == "local"
        if operation == "embedding":
            assert request.url.path == "/v1/embeddings"
            return httpx.Response(200, json={"model": "local", "data": [{"index": 0, "embedding": [0.1]}]})
        assert request.url.path == "/v1/chat/completions"
        assert ("response_format" in body) == (operation == "structured")
        assert "tools" not in body
        return httpx.Response(200, json={"model": "local", "choices": [
            {"finish_reason": "stop", "message": {"content": "{}"}}]})

    original = httpx.AsyncClient
    def client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    if operation == "catalog":
        assert len(asyncio.run(adapter.installed())) == 1
    elif operation == "embedding":
        assert asyncio.run(adapter.embed("local", "test", 2048)) == [0.1]
    else:
        result = asyncio.run(adapter.complete_messages(
            "local", [{"role": "user", "content": "test"}], 128,
            json_mode=operation == "structured"))
        assert result == {"content": "{}"}
    assert len(calls) == 1


def test_manifest_rejects_hard_link(tmp_path):
    path=manifest(tmp_path,"localai")
    (tmp_path/"other.json").hardlink_to(path)
    with pytest.raises(PermissionError):
        read_manifest(tmp_path,"localai")


@pytest.mark.parametrize("reason,message,code",[
    ("length",{"thinking":"not a final answer","content":""},"output_budget_exhausted"),
    ("stop",{"thinking":"not a final answer","content":""},"empty_final_text"),
    ("length",{"content":"partial"},"output_budget_exhausted"),
    ("stop",{"tool_calls":[{}]},"unexpected_tool_request"),
])
def test_bounded_generation_rejects_nonfinal_qwen_output(monkeypatch,reason,message,code):
    def handler(request):
        if request.url.path=="/api/show":
            return httpx.Response(200,json={"capabilities":["completion","thinking"]})
        body=json.loads(request.content)
        assert body["think"] is False
        assert body["options"]=={"num_ctx":4096,"num_predict":128,"temperature":0}
        return httpx.Response(200,json={"model":"qwen3:4b","done":True,"done_reason":reason,"message":message})
    monkeypatch.setattr(runtime,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    with pytest.raises(runtime.InferenceResponseError) as error:
        asyncio.run(runtime.OllamaProvider().generate("qwen3:4b","2+2",4096,128))
    assert error.value.code==code


@pytest.mark.parametrize("contract",["developer-edits-v1","developer-lines-v1","developer-target-line-v1"])
@pytest.mark.parametrize("case",["unknown","chat","unpinned","fallback","provider"])
def test_developer_contract_requires_fixed_pinned_local_coding(env,case,contract):
    g,catalog,root,provider=env
    kwargs={"task":"coding","pinned":"small@"+"b"*64,"max_attempts":1,
            "response_contract":contract}
    if case=="unknown":
        kwargs["response_contract"]="arbitrary"
    elif case=="chat":
        kwargs["task"]="chat"
    elif case=="unpinned":
        kwargs["pinned"]=None
    elif case=="fallback":
        kwargs["max_attempts"]=2
    else:
        kwargs["provider"]=provider
    with pytest.raises(ValueError,match="Unsupported structured"):
        asyncio.run(runtime.generate_local(g,catalog,root,"prompt",
                    context=2048,output=128,preference="balanced",**kwargs))
    assert provider.calls==[]


def test_indexed_developer_schema_is_fixed_and_has_no_old_field(monkeypatch):
    calls=[]
    async def post(self,path,body):
        calls.append((path,body))
        return {"model":"qwen3:4b","done":True,"done_reason":"stop",
                "message":{"content":'{"edits":[]}'}}
    monkeypatch.setattr(runtime.OllamaProvider,"_post",post)
    result=asyncio.run(runtime.OllamaProvider().generate_developer_lines(
        "qwen3:4b","prompt",4096,128))
    assert result["text"]=='{"edits":[]}'
    assert len(calls)==1 and calls[0][0]=="/api/chat"
    body=calls[0][1]
    schema=body["format"]
    item=schema["properties"]["edits"]["items"]
    assert set(item["required"])=={"path","line","new"}
    assert set(item["properties"])=={"path","line","new"}
    assert item["properties"]["line"]=={"type":"integer","minimum":1}
    assert item["additionalProperties"] is False
    assert schema["additionalProperties"] is False
    assert schema["properties"]["edits"]["maxItems"]==2
    assert body["think"] is False and body["keep_alive"]==0 and "tools" not in body


def test_targeted_developer_schema_accepts_only_replacement_body(monkeypatch):
    calls=[]
    async def post(self,path,body):
        calls.append((path,body))
        return {"model":"qwen3:4b","done":True,"done_reason":"stop",
                "message":{"content":'{"new":"fixed"}'}}
    monkeypatch.setattr(runtime.OllamaProvider,"_post",post)
    result=asyncio.run(runtime.OllamaProvider().generate_developer_target(
        "qwen3:4b","prompt",4096,128))
    assert result["text"]=='{"new":"fixed"}'
    assert len(calls)==1 and calls[0][0]=="/api/chat"
    body=calls[0][1]
    assert body["format"]=={"type":"object","additionalProperties":False,
                             "required":["new"],"properties":{"new":{"type":"string"}}}
    assert body["think"] is False and body["keep_alive"]==0 and "tools" not in body


@pytest.mark.parametrize("action,permission", [
    ("chat.generate", "models.read"),
    ("chat.generate", "resources.read"),
    ("chat.generate", "chat.generate"),
    ("models.embed", "models.read"),
    ("models.embed", "resources.read"),
    ("models.embed", "models.embed"),
])
def test_pending_inference_cancels_on_policy_change_without_epoch(tmp_path, action, permission):
    from nexus.guardian import Policy, RuntimeGuardian
    g = RuntimeGuardian(tmp_path / "guardian.db", Policy(
        allowed=frozenset({"models.read", "resources.read", action})))
    epoch = g.epoch
    cancelled = []

    async def operation():
        try:
            old = g.policy
            g.policy = Policy(old.allowed - {permission}, old.approval_required)
            assert g.epoch == epoch
            await asyncio.Event().wait()
        finally:
            cancelled.append(True)

    async def scenario():
        with pytest.raises(PermissionError):
            await asyncio.wait_for(runtime.guarded(g, epoch, action, operation), timeout=3)
        assert cancelled == [True]

    asyncio.run(scenario())
