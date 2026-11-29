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
