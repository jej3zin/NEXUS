import json
import pytest
from fastapi.testclient import TestClient
import httpx

from nexus.main import app
from nexus import model_router_runtime as runtime


def test_runtime_authenticated_contract(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = {"name": "test:latest", "digest": "a"*64, "tasks": ["chat", "embedding"],
         "context_tokens": 4096, "quantization": "Q4", "device": "cpu",
         "ram_mib": 512, "vram_mib": 0, "quality": 3, "latency": 4}
    async def installed(self):
        return [{"name": p["name"], "digest": p["digest"], "size_bytes": 100}]
    async def generate(self, name, prompt, context, output):
        assert name == p["name"] and context == 2048 and output == 128
        return {"text": "ok", "effective_context": context}
    async def embed(self, name, text, context):
        assert name == p["name"]
        return [0.1, -0.2]
    monkeypatch.setattr(runtime.OllamaProvider, "installed", installed)
    monkeypatch.setattr(runtime.OllamaProvider, "generate", generate)
    monkeypatch.setattr(runtime.OllamaProvider, "embed", embed)
    monkeypatch.setattr(runtime, "snapshot", lambda root: {"ram": {"available": 4096*1024**2}})
    monkeypatch.setattr(runtime, "gpu_snapshot", lambda: [])
    with TestClient(app, base_url="http://127.0.0.1") as c:
        base = "/api/v1/model-router"
        body = {"prompt": "test", "context_tokens": 2048, "output_tokens": 128, "confirmed": True}
        assert c.post(base + "/generate", json=body).status_code == 401
        c.headers["Authorization"] = "Bearer " + app.state.token
        g = app.state.core.guardian
        app.state.model_catalog.save(g, p, [{"name": p["name"], "digest": p["digest"]}], 0, True)
        assert c.post(base + "/generate", json=dict(body, confirmed=False)).status_code == 403
        assert c.post(base + "/generate", json=dict(body, name=p["name"])).status_code == 422
        assert c.post(base + "/generate?provider=remote", json=body).status_code == 422
        assert c.post(base + "/generate", json=dict(body, name=p["name"], digest=p["digest"], max_attempts=2)).status_code == 422
        response = c.post(base + "/generate", json=dict(body, name=p["name"], digest=p["digest"]))
        assert response.status_code == 200, response.text
        assert response.json()["identity"] == p["name"] + "@" + p["digest"]
        embedding = {"name": p["name"], "digest": p["digest"], "text": "test",
                     "context_tokens": 2048, "expected_dimensions": 2, "confirmed": True}
        response = c.post(base + "/embed", json=embedding)
        assert response.status_code == 200, response.text
        assert response.json()["space"].startswith("ollama:embed:v1:")
        assert c.post(base + "/embed", json=dict(embedding, expected_dimensions=3)).status_code == 422
        g.set_stopped(True)
        assert c.post(base + "/generate", json=body).status_code == 403
        assert c.post(base + "/embed", json=embedding).status_code == 403


@pytest.mark.parametrize("provider", ["llamacpp", "localai"])
def test_alternate_provider_api_uses_own_reviewed_catalog(tmp_path,monkeypatch,provider):
    from nexus.model_compatible import CompatibleProvider
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    p={"name":"same","digest":"a"*64,"tasks":["chat","embedding"],"context_tokens":4096,"quantization":"Q4","device":"cpu","ram_mib":512,"vram_mib":0,"quality":3,"latency":4}
    calls=[]
    async def request(self,method,endpoint,payload=None):
        self._check_config()
        calls.append(endpoint)
        assert self.provider_id==provider
        if endpoint=="/v1/models":
            return {"data":[{"id":"same"},{"id":"unreviewed"}]}
        if endpoint=="/v1/chat/completions":
            return {"model":"same","choices":[{"finish_reason":"stop","message":{"content":"ok"}}]}
        assert endpoint=="/v1/embeddings"
        return {"model":"same","data":[{"index":0,"embedding":[0.1,0.2]}]}
    monkeypatch.setattr(CompatibleProvider,"_request",request)
    monkeypatch.setattr(runtime,"snapshot",lambda _ : {"ram":{"available":4096*1024**2}})
    monkeypatch.setattr(runtime,"gpu_snapshot",lambda:[])
    with TestClient(app,base_url="http://127.0.0.1") as c:
        c.headers["Authorization"]="Bearer "+app.state.token
        base="/api/v1/model-router"
        suffix="?provider="+provider
        assert c.get(base+"/catalog"+suffix).status_code==503
        assert calls==[]
        path=app.state.db.parent/("model-"+provider+"-identities.json")
        path.write_text(json.dumps({"port":8080,"models":{"same":"a"*64}}))
        path.chmod(0o600)
        body={"profile":p,"expected_revision":0,"confirmed":True}
        assert c.post(base+"/profiles"+suffix,json=body).status_code==200
        listed=c.get(base+"/catalog"+suffix).json()
        assert listed["provider"]==provider and len(listed["installed"])==1
        assert listed["installed"][0]["identity_source"]=="operator_manifest"
        assert not app.state.model_catalog.list(app.state.core.guardian)
        other="llamacpp" if provider=="localai" else "localai"
        assert not app.state.model_catalogs[other].list(app.state.core.guardian)
        generation={"prompt":"hello","context_tokens":2048,"output_tokens":128,"name":"same","digest":"a"*64,"confirmed":True}
        response=c.post(base+"/generate"+suffix,json=generation)
        assert response.status_code==200,response.text
        assert response.json()["provider"]==provider and response.json()["effective_context"] is None
        embedding={"name":"same","digest":"a"*64,"text":"test","context_tokens":2048,"confirmed":True}
        response=c.post(base+"/embed"+suffix,json=embedding)
        assert response.status_code==200,response.text
        assert response.json()["space"].startswith(provider+":embed:v1:")
        path.unlink()
        assert c.post(base+"/generate"+suffix,json=generation).status_code==503
