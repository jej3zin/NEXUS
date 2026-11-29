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
