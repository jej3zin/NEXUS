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
