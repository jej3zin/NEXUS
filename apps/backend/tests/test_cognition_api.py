from fastapi.testclient import TestClient
from nexus.main import app


def test_cognition_auth_and_stop(tmp_path,monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as client:
        base="/api/v1/cognition"
        body={"prior":0.2,"likelihood_true":0.8,"likelihood_false":0.1,"assumption":"Hypothetical"}
        assert client.post(base+"/estimate",json=body).status_code==401
        client.headers["Authorization"]="Bearer "+app.state.token
        result=client.post(base+"/estimate",json=body)
        assert result.status_code==200
        assert result.json()["calibrated"] is False
        assert client.post(base+"/estimate",json=dict(body,prior=True)).status_code==422
        graph={"nodes":[{"id":"a","op":"root","parents":[],"value":True}],
               "interventions":{"a":False},"observations":{"a":False},"assumptions":["Hypothetical"]}
        result=client.post(base+"/simulate",json=graph)
        assert result.status_code==200
        assert result.json()["status"]=="abstain"
        assert client.post(base+"/evidence",json={"records":[]}).json()==[]
        app.state.core.guardian.set_stopped(True)
        assert client.post(base+"/estimate",json=body).status_code==403


def test_cognition_records_and_planner_context(tmp_path,monkeypatch):
    from unittest.mock import AsyncMock
    from nexus import projects_api
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        base="/api/v1/cognition"
        source=app.state.learning.propose("feedback","Review assumptions","user",0.0)
        app.state.learning.review(source["id"],"approved","Checked")
        payload={"method":"evidence","payload":{"records":[
            {"id":"e1","claim":"h1","stance":"supports","source":"A","statement":"support"},
            {"id":"e2","claim":"h1","stance":"opposes","source":"B","statement":"oppose"}]},
            "links":[{"kind":"learning","id":source["id"]}],"note":"Reviewed","confirmed":True}
        case=client.post(base+"/cases",json=payload)
        assert case.status_code==201,case.text
        ident=case.json()["id"]
        fake=AsyncMock(return_value={"tasks":[],"plan":{"risks":[]}})
        monkeypatch.setattr(projects_api,"preview",fake)
        response=client.post("/api/v1/projects/preview",json={"objective":"Plan","model":"local","cognition_case_id":ident,"confirmed":True})
        assert response.status_code==200,response.text
        assert fake.await_args.args[-1]["conflicting_claims"]==1
        assert "conflito" in response.json()["plan"]["risks"][0]
        forecast=client.post(base+"/forecasts",json={"cohort":"test","event":"Event","probability":0.5,"assumption":"Assumed","confirmed":True})
        assert forecast.status_code==201
        path=base+"/forecasts/"+forecast.json()["id"]+"/resolve"
        assert client.post(path,json={"outcome":True,"note":"Observed","confirmed":True}).status_code==200
        assert client.post(path,json={"outcome":False,"note":"Changed","confirmed":True}).status_code==422
        assert client.get(base+"/scores/test").json()["status"]=="abstain"
        assert client.post(base+"/cases/"+ident+"/delete",json={"confirmed":True}).status_code==200
        assert client.get(base+"/cases/"+ident).status_code==404
