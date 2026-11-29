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


def test_extended_review_routes(tmp_path,monkeypatch):
    from unittest.mock import AsyncMock
    from nexus import metacognition_api
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        base="/api/v1/metacognition"
        compared=client.post(base+"/compare",json={"baseline":"required","candidate":"other","criteria":[{"id":"a","literal":"required","required":True}]})
        assert compared.status_code==200 and compared.json()["regressions"]==["a"]
        agent=app.state.agents.submit("reviewer","Review")
        assert client.get(base+"/targets/agent/"+agent["id"]).json()["issues"]==["agent_not_completed","missing_result"]
        task={"key":"a","title":"Review","acceptance":"Checked","depends_on":[],"kind":"manual","arguments":{}}
        project=client.post("/api/v1/projects",json={"objective":"Plan","tasks":[task]}).json()
        assert client.get(base+"/targets/project/"+project["id"]).json()["state"]=="draft"
        fake=AsyncMock(return_value={"issues":[],"limitations":[],"suggestion":"Review","verified":False,"requires_review":True})
        monkeypatch.setattr(metacognition_api,"critique",fake)
        payload={"objective":"Review","candidate":"Answer","model":"local","confirmed":False}
        assert client.post(base+"/critique",json=payload).status_code==403
        fake.assert_not_awaited()
        assert client.post(base+"/critique",json=dict(payload,confirmed=True)).status_code==200
        source=app.state.learning.propose("feedback","Checked","user",0)
        app.state.learning.review(source["id"],"approved","Checked")
        case=client.post("/api/v1/cognition/cases",json={"method":"evidence","payload":{"records":[]},"links":[{"kind":"learning","id":source["id"]}],"note":"Checked","confirmed":True}).json()
        data={"entries":[],"priority":"normal","complexity":"simple","risk":"high","case_id":case["id"]}
        session=client.post(base+"/sessions",json=data).json()
        path=base+"/sessions/"+session["id"]
        proposal=client.post(path+"/correction",json={"note":"Review","confirmed":True}).json()
        assert client.get(base+"/corrections/"+proposal["id"]).json()["state"]=="pending"
        app.state.learning.review(proposal["id"],"approved","Checked")
        assert client.get(base+"/corrections/"+proposal["id"]).json()["state"]=="approved"
        assert client.post("/api/v1/cognition/cases/"+case["id"]+"/delete",json={"confirmed":True}).status_code==200
        assert client.get(path).status_code==404
        assert client.delete(path).status_code==200
