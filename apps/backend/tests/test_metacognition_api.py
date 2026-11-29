from fastapi.testclient import TestClient
from nexus.main import app


def test_review_lifecycle_and_guardian_stop(tmp_path,monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as client:
        base="/api/v1/metacognition/sessions"
        data={"entries":[],"priority":"normal","complexity":"simple","risk":"high"}
        assert client.post(base,json=data).status_code==401
        client.headers["Authorization"]="Bearer "+app.state.token
        created=client.post(base,json=data)
        assert created.status_code==201,created.text
        path=base+"/"+created.json()["id"]
        assert client.post(path+"/revise",json={"entries":[],"expected_round":2}).status_code==422
        assert client.post(path+"/revise",json={"entries":[],"expected_round":1}).json()["round"]==2
        assert client.post(path+"/correction",json={"note":"Review","confirmed":"true"}).status_code==422
        result=client.post(path+"/correction",json={"note":"Review","confirmed":True})
        assert result.status_code==201 and result.json()["state"]=="pending"
        assert client.post("/api/v1/guardian/stop").status_code==200
        assert not app.state.metacognition.sessions
        assert client.get(path).status_code==403
        assert client.post("/api/v1/guardian/resume").status_code==200
        assert client.get(path).status_code==404
