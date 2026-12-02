from fastapi.testclient import TestClient
from nexus.main import app
from nexus import model_router_api


def test_router_foundation_auth_and_preview(tmp_path,monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    p={"name":"local","digest":"a"*64,"tasks":["chat"],"context_tokens":4096,"quantization":"Q4","device":"cpu","ram_mib":1024,"vram_mib":0,"quality":3,"latency":4}
    async def installed(self):
        return [{"name":p["name"],"digest":p["digest"],"size_bytes":100}]
    monkeypatch.setattr(model_router_api.OllamaCatalog,"installed",installed)
    monkeypatch.setattr(model_router_api,"snapshot",lambda _:{"ram":{"available":4096*1024*1024}})
    monkeypatch.setattr(model_router_api,"gpu_snapshot",lambda:[])
    with TestClient(app,base_url="http://127.0.0.1") as c:
        base="/api/v1/model-router"
        assert c.get(base+"/catalog").status_code==401
        c.headers["Authorization"]="Bearer "+app.state.token
        body={"profile":p,"expected_revision":0,"confirmed":True}
        assert c.post(base+"/profiles",json=dict(body,confirmed="true")).status_code==422
        assert c.post(base+"/profiles",json=body).status_code==200
        preview=c.post(base+"/preview",json={"task":"chat","context_tokens":2048,"preference":"balanced"})
        assert preview.status_code==200,preview.text
        assert preview.json()["selected"]["profile"]["name"]=="local"
        assert preview.json()["automatic_execution"] is False
        app.state.core.guardian.set_stopped(True)
        assert c.get(base+"/catalog").status_code==403
