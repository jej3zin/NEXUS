from fastapi.testclient import TestClient
from nexus.main import app

def test_advanced_memory_workflow(tmp_path,monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as client:
        base="/api/v1/advanced-memory"
        assert client.get(base+"/duplicates").status_code==401
        client.headers["Authorization"]="Bearer "+app.state.token
        a=client.post("/api/v1/memories",json={"content":"Note alpha"}).json()
        b=client.post("/api/v1/memories",json={"content":"Other context"}).json()
        path=base+"/records/"+a["id"]
        body={"layer":"semantic","pinned":False,"expected_revision":0,"confirmed":True}
        assert client.post(path+"/classify",json=dict(body,confirmed="true")).status_code==422
        assert client.post(path+"/classify",json=body).json()["revision"]==1
        assert client.post(path+"/classify",json=body).status_code==422
        assert client.post(base+"/links",json={"left":a["id"],"right":b["id"],"relation":"relates","provenance":"Checked","confirmed":True}).status_code==201
        assert len(client.get(base+"/search",params={"q":"alpha"}).json()["items"])==2
        assert client.delete("/api/v1/memories/"+b["id"]).status_code==200
        assert client.get(base+"/graph/"+a["id"]).json()["edges"]==[]
        app.state.core.guardian.set_stopped(True)
        assert client.get(path).status_code==403


def test_revision_and_vault_api(tmp_path,monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        base="/api/v1/advanced-memory"
        created=client.post("/api/v1/memories",json={"content":"Original"}).json()
        path=base+"/records/"+created["id"]
        row=client.get(path).json()
        expected={"expected_digest":row["digest"],"expected_revision":0,"confirmed":True}
        assert client.post(path+"/vault/export",json={"base_digest":row["digest"],"confirmed":True}).status_code==200
        assert client.post(path+"/delete",json=expected).status_code==403
        changed=client.post(path+"/revise",json=dict(expected,content="Changed",note="Review"))
        assert changed.status_code==200,changed.text
        assert client.get(path+"/history").json()[0]["content"]=="Original"
        assert client.post(path+"/revise",json=dict(expected,content="Stale",note="Review")).status_code==422
        assert client.post(base+"/index/clear",json={"confirmed":False}).status_code==403


def test_routed_memory_api_reviewed_digest_and_permissions(tmp_path,monkeypatch):
    from nexus import model_router_runtime as runtime
    from nexus.model_compatible import CompatibleProvider
    import json
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    monkeypatch.setattr(runtime,"snapshot",lambda _:{"ram":{"available":4096*1024**2}})
    monkeypatch.setattr(runtime,"gpu_snapshot",lambda:[])
    calls=[]
    async def request(self,method,endpoint,payload=None):
        self._check_config()
        calls.append(endpoint)
        if endpoint=="/v1/models":
            return {"data":[{"id":"embedding"}]}
        assert endpoint=="/v1/embeddings"
        return {"model":"embedding","data":[{"index":0,"embedding":[1.0,1.0]}]}
    monkeypatch.setattr(CompatibleProvider,"_request",request)
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        base="/api/v1/advanced-memory"
        digest="a"*64
        body={"model":"embedding","provider":"localai","digest":digest,"context_tokens":2048,"confirmed":True}
        assert client.post(base+"/index/rebuild",json=dict(body,confirmed=False)).status_code==403
        missing=dict(body)
        missing.pop("digest")
        assert client.post(base+"/index/rebuild",json=missing).status_code==422
        assert calls==[]
        path=app.state.db.parent/"model-localai-identities.json"
        path.write_text(json.dumps({"port":8080,"models":{"embedding":digest}}))
        path.chmod(0o600)
        profile={"name":"embedding","digest":digest,"tasks":["embedding"],"context_tokens":4096,"quantization":"Q4","device":"cpu","ram_mib":512,"vram_mib":0,"quality":3,"latency":3}
        app.state.model_catalogs["localai"].save(app.state.core.guardian,profile,[{"name":"embedding","digest":digest}],0,True)
        row=client.post("/api/v1/memories",json={"content":"Canonical memory"}).json()
        response=client.post(base+"/index/rebuild",json=body)
        assert response.status_code==200,response.text
        assert response.json()["indexed"]==1
        response=client.post(base+"/hybrid",json=dict(body,query="unmatched"))
        assert response.status_code==200,response.text
        assert response.json()["items"][0]["id"]==row["id"]
        assert client.post(base+"/index/clear",json={"confirmed":True}).json()=={"removed":1}
        assert client.get(base+"/records/"+row["id"]).json()["content"]=="Canonical memory"
