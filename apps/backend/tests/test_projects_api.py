from fastapi.testclient import TestClient
from nexus.main import app


def test_project_api_workflow(tmp_path,monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as client:
        base="/api/v1/projects"
        assert client.get(base).status_code==401
        client.headers["Authorization"]="Bearer "+app.state.token
        task={"key":"first","title":"Prepare","acceptance":"Checked","depends_on":[],"kind":"manual","arguments":{}}
        invalid=dict(task,depends_on=["first"])
        assert client.post(base,json={"objective":"Plan","tasks":[invalid]}).status_code==409
        created=client.post(base,json={"objective":"Plan","tasks":[task]})
        assert created.status_code==201,created.text
        path=base+"/"+created.json()["id"]
        assert client.post(path+"/tasks/first/accept",json={"confirmed":True,"note":"Checked"}).status_code==409
        assert client.post(path+"/control/approve",json={"confirmed":"true"}).status_code==422
        assert client.post(path+"/control/approve",json={"confirmed":False}).status_code==403
        assert client.post(path+"/control/approve",json={"confirmed":True}).status_code==200
        result=client.post(path+"/tasks/first/accept",json={"confirmed":True,"note":"Checked"})
        assert result.status_code==200 and result.json()["state"]=="completed"
        assert client.get(path+"/audit").json()[0]["action"]=="completed"
        app.state.core.guardian.set_stopped(True)
        assert client.get(base).status_code==403


def test_revision_and_batch_api(tmp_path,monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    from nexus import projects_api
    monkeypatch.setattr(projects_api,"admit",lambda _:None)
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        base="/api/v1/projects"
        task={"key":"review","title":"Review","acceptance":"Checked","depends_on":[],"kind":"agent","arguments":{"role":"reviewer","goal":"Review assumptions"}}
        p=client.post(base,json={"objective":"Plan","tasks":[task],"plan":{"max_attempts":1,"milestones":["review"]}})
        assert p.status_code==201,p.text
        path=base+"/"+p.json()["id"]
        assert client.post(path+"/control/approve",json={"confirmed":True}).status_code==200
        assert client.post(path+"/batch",json={"keys":["review"],"confirmed":False}).status_code==403
        result=client.post(path+"/batch",json={"keys":["review"],"confirmed":True})
        assert result.status_code==200,result.text
        assert result.json()["tasks"][0]["result"]["agent"]=="reviewer"
        assert client.post(path+"/control/pause",json={"confirmed":True}).status_code==200
        revision=client.post(base,json={"objective":"Revised","tasks":[task],"plan":{"parent":p.json()["id"],"reason":"New strategy"}})
        assert revision.status_code==201,revision.text
        new=base+"/"+revision.json()["id"]
        assert client.post(new+"/control/approve",json={"confirmed":True}).status_code==200
        assert client.get(path).json()["state"]=="superseded"
        assert client.get(new).json()["completed"]==0


def test_resume_requires_current_checkpoint_from_desktop_entrypoint(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        base = "/api/v1/projects"
        task = {"key":"review","title":"Revisar","acceptance":"Conferido","depends_on":[],"kind":"manual","arguments":{}}
        project = client.post(base, json={"objective": "Entrega", "tasks": [task]}).json()
        path = base + "/" + project["id"]
        assert client.post(path + "/control/approve", json={"confirmed": True}).status_code == 200
        assert client.post(path + "/control/pause", json={"confirmed": True}).status_code == 200
        assert client.post(path + "/control/resume", json={"confirmed": True}).status_code == 409
        receipt = client.get(path).json()["recovery"]["resume"]
        payload = {"confirmed": True, "expected_checkpoint": receipt}
        assert client.post(path + "/control/resume", json=payload).status_code == 200
        assert client.post(path + "/control/pause", json={"confirmed": True}).status_code == 200
        assert client.post(path + "/control/resume", json=payload).status_code == 409


def test_coordination_api_requires_current_batch_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        base = "/api/v1/projects"
        client.headers["Authorization"] = "Bearer " + app.state.token
        tasks = [
            {"key": "prepare", "title": "Prepare", "acceptance": "Checked", "depends_on": [],
             "kind": "manual", "arguments": {}},
            {"key": "review", "title": "Review", "acceptance": "Checked", "depends_on": [],
             "kind": "agent", "arguments": {"role": "reviewer", "goal": "Review assumptions"}},
        ]
        created = client.post(base, json={"objective": "Plan", "tasks": tasks})
        assert created.status_code == 201
        path = base + "/" + created.json()["id"]
        assert client.post(path + "/control/approve", json={"confirmed": True}).status_code == 200
        view = client.get(path).json()["coordination"]
        assert view["suggested_batch"] == ["review"]
        assert view["authorization_to_execute"] is False
        assert client.post(path + "/tasks/prepare/accept", json={"confirmed": True, "note": "Checked"}).status_code == 200
        reply = client.post(path + "/batch", json={"keys": ["review"], "confirmed": True,
                            "expected_checkpoint": view["state_sha256"]})
        assert reply.status_code == 409
        assert client.get(path).json()["attempts_used"] == 0
        app.state.core.guardian.set_stopped(True)
        assert client.get(path).status_code == 403
