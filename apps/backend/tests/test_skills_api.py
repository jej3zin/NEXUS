from fastapi.testclient import TestClient
from nexus.main import app


def test_skill_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        base = "/api/v1/skills"
        assert client.get(base).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        source = client.post("/api/v1/learning/proposals", json={"kind":"feedback","content":"Normalize text","source":"user","confidence":0.5}).json()
        body = {"slug":"normalize","description":"Normalize whitespace","kind":"text.normalize","learning_id":source["id"]}
        assert client.post(base,json=body).status_code == 409
        reviewed = client.post("/api/v1/learning/proposals/"+source["id"]+"/review",json={"decision":"approved","note":"checked"})
        assert reviewed.status_code == 200
        created = client.post(base,json=body)
        assert created.status_code == 201, created.text
        path = base+"/normalize/1"
        assert client.post(path+"/run",json={"text":" hello "}).status_code == 403
        assert client.post(path+"/evaluate").json()["evaluation"]["passed"] == 6
        assert client.post(path+"/review",json={"decision":"approved","note":"checked","confirmed":"true"}).status_code == 422
        assert client.post(path+"/review",json={"decision":"approved","note":"checked","confirmed":True}).status_code == 200
        assert client.post(path+"/activate",json={"confirmed":False}).status_code == 403
        assert client.post(path+"/activate",json={"confirmed":True}).status_code == 200
        assert client.post(path+"/run",json={"text":" hello   world "}).json()["output"] == {"text":"hello world"}
        assert client.get(base).json()[0]["active"] is True
        assert client.post(path+"/deactivate",json={"confirmed":True}).status_code == 200
        assert client.post(path+"/run",json={"text":"hello"}).status_code == 403
        assert client.get(base+"/audit").json()[0]["action"] == "deactivated"
        app.state.core.guardian.set_stopped(True)
        assert client.get(base).status_code == 403
