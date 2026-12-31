import json
import httpx
import pytest
from fastapi.testclient import TestClient
from nexus.main import app
from nexus import intelligence, resources

@pytest.mark.parametrize(("mode", "expected_options"), [
    ("balanced", {"num_ctx": 4096, "num_predict": 1024}),
    ("economy", {"num_ctx": 2048, "num_predict": 512, "num_thread": 2}),
    ("performance", {"num_ctx": 4096, "num_predict": 1024}),
])
def test_intelligence(tmp_path, monkeypatch, mode, expected_options):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    def handler(request):
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local:latest"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        assert json.loads(request.content)["stream"] is True
        assert json.loads(request.content)["keep_alive"] == (30 if mode == "performance" else 0)
        assert json.loads(request.content)["options"] == expected_options
        return httpx.Response(200, text='{"message":{"content":"hello"},"done":false}\n{"done":true}\n')
    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url=intelligence.OLLAMA, transport=httpx.MockTransport(handler)))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        assert c.get("/api/v1/models").status_code == 401
        assert c.post("/api/v1/chat", json={"model":"local:latest","message":"hello"}).status_code == 401
        c.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        assert c.get("/api/v1/models").json() == {"models": ["local:latest"]}
        assert c.post("/api/v1/chat", json={"model":"unknown","message":"hello"}).status_code == 400
        response = c.post("/api/v1/chat", json={"model":"local:latest","message":"hello"})
        assert response.status_code == 200
        assert [json.loads(line) for line in response.text.splitlines()] == [
            {"content":"hello","done":False}, {"content":"","done":True}]


def test_routed_chat_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    from nexus import model_router_api
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    digest = "a" * 64
    calls = []
    effective = [4096]
    async def preview(body, request):
        assert body.context_tokens == 4096
        return {"selected": {"identity": "local:latest@" + digest}}
    monkeypatch.setattr(model_router_api, "preview", preview)
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local:latest"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        calls.append(json.loads(request.content))
        return httpx.Response(200, text=json.dumps({"done": True, "context_length": effective[0], "message": {"content": "Resposta local."}}) + "\n")
    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url=intelligence.OLLAMA, transport=httpx.MockTransport(handler)))
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        body = {"model": "local:latest", "message": "hello", "routing": {
            "digest": digest, "context_tokens": 4096, "task": "chat", "preference": "balanced"}}
        response = c.post("/api/v1/chat", json=body)
        assert response.status_code == 200
        assert calls[-1]["options"]["num_ctx"] == 4096
        assert "Ollama catalog/metadata and reviewed route accepted" in calls[-1]["messages"][0]["content"]
        assert digest not in calls[-1]["messages"][0]["content"]
        assert json.loads(response.text)["effective_context"] == 4096
        status = c.post("/api/v1/chat", json=dict(body, message="Quais são suas capacidades?"))
        assert status.status_code == 200
        report = json.loads(status.text)["content"]
        assert "Ollama; catálogo, metadados e rota revisada aceitos" in report
        assert "não realizou inferência neural" in report
        assert digest not in report
        assert len(calls) == 1
        effective[0] = 2048
        response = c.post("/api/v1/chat", json=body)
        assert json.loads(response.text)["reason"] == "context_mismatch"
        body["routing"]["digest"] = "b" * 64
        assert c.post("/api/v1/chat", json=body).status_code == 409
        assert len(calls) == 2
        body.pop("routing")
        assert c.post("/api/v1/chat", json=body).status_code == 200
        assert calls[-1]["options"]["num_ctx"] == 4096


@pytest.mark.parametrize("change", ["routing", "ram"])
def test_chat_rechecks_admission_before_provider_generation(tmp_path, monkeypatch, change):
    from nexus import model_router_api, resources
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    digest="a"*64
    previews=[]
    admissions=[]
    generations=[]
    async def preview(body, request):
        previews.append(True)
        if change=="routing" and len(previews)>1:
            return {"selected":None}
        return {"selected":{"identity":"local:latest@"+digest}}
    def admit(root):
        admissions.append(True)
        if change=="ram" and len(admissions)>1:
            raise RuntimeError("Insufficient local resources")
    def handler(request):
        if request.url.path=="/api/tags":
            return httpx.Response(200,json={"models":[{"name":"local:latest"}]})
        if request.url.path=="/api/show":
            return httpx.Response(200,json={})
        generations.append(request)
        return httpx.Response(200,text='{"done":true}\n')
    monkeypatch.setattr(model_router_api,"preview",preview)
    monkeypatch.setattr(resources,"admit",admit)
    monkeypatch.setattr(intelligence,"client",lambda:httpx.AsyncClient(base_url=intelligence.OLLAMA,transport=httpx.MockTransport(handler)))
    with TestClient(app,base_url="http://127.0.0.1") as c:
        c.headers["Authorization"]="Bearer "+app.state.token
        body={"model":"local:latest","message":"Private context","routing":{"digest":digest,"context_tokens":4096,"task":"chat","preference":"balanced"}}
        response=c.post("/api/v1/chat",json=body)
        assert response.status_code==200
        assert json.loads(response.text)["reason"]==("routing_changed" if change=="routing" else "resource_unavailable")
        assert generations==[]
        assert not intelligence.generation.locked()


@pytest.mark.parametrize("case", ["recovered", "repeated", "revoked", "route", "ram",
                                 "partial", "unrouted", "other_status", "memory"])
def test_chat_runner_start_failure(tmp_path, monkeypatch, case):
    from nexus import model_router_api

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    digest = "a" * 64
    posts = []
    previews = []
    checks = []

    async def preview(body, request):
        previews.append(body)
        if case == "route" and len(previews) > 2:
            return {"selected": None}
        return {"selected": {"identity": "local:latest@" + digest}}

    def admit(root):
        checks.append(root)
        if case == "ram" and len(checks) > 2:
            raise RuntimeError("Insufficient local resources")

    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local:latest"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={})
        assert request.url.path == "/api/chat"
        posts.append(request.content)
        if case == "partial":
            return httpx.Response(200, text='{"message":{"content":"partial"},"done":false}\n')
        if case == "revoked":
            app.state.core.guardian.set_stopped(True)
        if case == "other_status":
            return httpx.Response(403)
        if len(posts) == 1 or case == "repeated":
            return httpx.Response(500, json={"error": "llama-server process has terminated: exit status 1"})
        return httpx.Response(200, text='{"message":{"content":"4"},"done":true}\n')

    monkeypatch.setattr(model_router_api, "preview", preview)
    monkeypatch.setattr(resources, "admit", admit)
    monkeypatch.setattr(intelligence, "client", lambda: httpx.AsyncClient(
        base_url=intelligence.OLLAMA, transport=httpx.MockTransport(handler)))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        body = {"model": "local:latest", "message": "Quanto é 2 + 2?", "routing": {
            "digest": digest, "context_tokens": 4096, "task": "chat", "preference": "balanced"}}
        if case == "unrouted":
            body.pop("routing")
        if case == "memory":
            body["memory_query"] = "local"
        response = client.post("/api/v1/chat", json=body)
        assert response.status_code == 200
        frames = [json.loads(line) for line in response.text.splitlines()]
        assert frames[-1]["done"] is True
        assert not intelligence.generation.locked()
        assert not intelligence.active_generations
        if case in {"recovered", "repeated"}:
            assert len(posts) == 2 and posts[0] == posts[1]
            assert len(previews) == 3 and len(checks) == 3
        else:
            assert len(posts) == 1
        if case == "recovered":
            assert frames == [{"content": "4", "done": True}]
        else:
            assert frames[-1]["error"]
            if case == "partial":
                assert frames[0] == {"content": "partial", "done": False}
            if case in {"revoked", "route", "ram"}:
                assert frames[-1]["reason"] == {"revoked": "guardian_stop", "route": "routing_changed",
                                                "ram": "resource_unavailable"}[case]


@pytest.mark.parametrize("mode", ["remote_host","remote_model","uppercase_cloud","changed_alias"])
def test_chat_rejects_remote_alias_before_private_context(tmp_path,monkeypatch,mode):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    model="ALIAS:CLOUD" if mode=="uppercase_cloud" else "alias"
    calls=[]
    def handler(request):
        calls.append(request.url.path)
        if request.url.path=="/api/tags":
            return httpx.Response(200,json={"models":[{"name":model}]})
        assert request.url.path=="/api/show"
        assert json.loads(request.content)=={"model":model}
        remote=mode in {"remote_host","remote_model"} or (mode=="changed_alias" and calls.count("/api/show")==2)
        return httpx.Response(200,json={(mode if mode!="changed_alias" else "remote_model"):"remote"} if remote else {})
    monkeypatch.setattr(intelligence,"client",lambda:httpx.AsyncClient(base_url=intelligence.OLLAMA,transport=httpx.MockTransport(handler)))
    with TestClient(app,base_url="http://127.0.0.1") as c:
        c.headers["Authorization"]="Bearer "+app.state.token
        response=c.post("/api/v1/chat",json={"model":model,"message":"private"})
        if mode=="changed_alias":
            assert response.status_code==200
            assert json.loads(response.text)["reason"]=="model_unavailable"
        else:
            assert response.status_code==415
        assert "/api/chat" not in calls
        assert not intelligence.generation.locked()


@pytest.mark.parametrize("mode", ["wrong_model","tool_call","oversized_frame","oversized_stream","partial_frame","invalid_done"])
def test_chat_rejects_invalid_provider_stream(tmp_path,monkeypatch,mode):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    from nexus import resources
    monkeypatch.setattr(resources,"admit",lambda _:None)
    frame={"message":{"content":"untrusted"},"done":True}
    if mode=="wrong_model":
        frame["model"]="other"
    elif mode=="tool_call":
        frame["message"]["tool_calls"]=[{"function":{"name":"unknown","arguments":{}}}]
    elif mode=="invalid_done":
        frame["done"]="true"
    elif mode=="oversized_frame":
        frame["message"]["content"]="x"*65536
    raw=json.dumps(frame).encode()+b"\n"
    if mode=="oversized_stream":
        raw=b"\n"*1_048_577
    elif mode=="partial_frame":
        raw=raw[:-1]
    def handler(request):
        if request.url.path=="/api/tags":
            return httpx.Response(200,json={"models":[{"name":"local"}]})
        if request.url.path=="/api/show":
            return httpx.Response(200,json={})
        assert request.url.path=="/api/chat"
        return httpx.Response(200,content=raw)
    monkeypatch.setattr(intelligence,"client",lambda:httpx.AsyncClient(base_url=intelligence.OLLAMA,transport=httpx.MockTransport(handler)))
    with TestClient(app,base_url="http://127.0.0.1") as c:
        c.headers["Authorization"]="Bearer "+app.state.token
        response=c.post("/api/v1/chat",json={"model":"local","message":"hello"})
        assert response.status_code==200
        assert json.loads(response.text)=={"error":"Local generation failed","done":True}
        assert not intelligence.generation.locked()


@pytest.mark.parametrize("provider", ["llamacpp","localai"])
@pytest.mark.parametrize("mode", ["normal","revoked","changed","wrong_digest","attachment","truncated","empty","diagnostic"])
def test_alternate_chat_pinned_provider_contract(tmp_path,monkeypatch,provider,mode):
    from nexus import resources, model_router_runtime as runtime
    from nexus.model_compatible import CompatibleProvider
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    monkeypatch.setattr(resources,"admit",lambda _:None)
    monkeypatch.setattr(runtime,"snapshot",lambda _:{"ram":{"available":4096*1024**2}})
    monkeypatch.setattr(runtime,"gpu_snapshot",lambda:[])
    digest="a"*64
    profile={"name":"local","digest":digest,"tasks":["chat"],"context_tokens":4096,"quantization":"Q4","device":"cpu","ram_mib":512,"vram_mib":0,"quality":3,"latency":4}
    calls=[]
    def deny_ollama():
        pytest.fail("Alternate chat must never invoke Ollama")
    monkeypatch.setattr(intelligence,"client",deny_ollama)

    async def fake_request(self,method,endpoint,payload=None):
        self._check_config()
        assert self.provider_id==provider
        calls.append(endpoint)
        if endpoint=="/v1/models":
            return {"data":[{"id":"local"}]}
        assert endpoint=="/v1/chat/completions"
        assert payload["model"]=="local" and payload["stream"] is False
        assert payload["messages"][-1]["content"]=="private question"
        provider_name = "llama.cpp" if provider == "llamacpp" else "LocalAI"
        assert ("Request preflight: " + provider_name + " reviewed route accepted") in payload["messages"][0]["content"]
        assert digest not in payload["messages"][0]["content"]
        if mode=="revoked":
            app.state.core.guardian.set_stopped(True)
            app.state.core.guardian.set_stopped(False)
        if mode=="changed":
            manifest.write_text(json.dumps({"port":8081,"models":{"local":digest}}))
        return {"model":"local","choices":[{
            "finish_reason":"length" if mode=="truncated" else "stop",
            "message":{"content":"" if mode=="empty" else "private answer"}
        }]}

    monkeypatch.setattr(CompatibleProvider,"_request",fake_request)
    with TestClient(app,base_url="http://127.0.0.1") as c:
        c.headers["Authorization"]="Bearer "+app.state.token
        manifest=app.state.db.parent/("model-"+provider+"-identities.json")
        manifest.write_text(json.dumps({"port":8080,"models":{"local":digest}}))
        manifest.chmod(0o600)
        app.state.model_catalogs[provider].save(app.state.core.guardian,profile,[{"name":"local","digest":digest}],0,True)
        body={"model":"local","message":"private question","routing":{"provider":provider,"digest":"b"*64 if mode=="wrong_digest" else digest,"context_tokens":2048,"task":"chat","preference":"balanced"}}
        if mode=="attachment":
            body["attachment"]={"kind":"txt","data":"aGVsbG8="}
        if mode=="diagnostic":
            body["message"]="Quais são suas capacidades?"
        response=c.post("/api/v1/chat",json=body)
        if mode=="diagnostic":
            assert response.status_code==200,response.text
            frame=json.loads(response.text)
            assert frame["done"] is True
            provider_name="llama.cpp" if provider=="llamacpp" else "LocalAI"
            assert ("Provedor observado nesta requisição: "+provider_name) in frame["content"]
            assert "não realizou inferência neural" in frame["content"]
            assert digest not in frame["content"]
            assert "/v1/chat/completions" not in calls
        elif mode=="normal":
            assert response.status_code==200,response.text
            assert json.loads(response.text)=={"content":"private answer","done":True}
            assert calls.count("/v1/chat/completions")==1
        elif mode in {"wrong_digest","attachment"}:
            assert response.status_code==(409 if mode=="wrong_digest" else 415)
            assert "/v1/chat/completions" not in calls
        else:
            assert response.status_code==200,response.text
            assert json.loads(response.text)["done"] is True
            assert "private answer" not in response.text
            assert "error" in json.loads(response.text)
        assert not intelligence.active_generations
        assert not intelligence.generation.locked()
