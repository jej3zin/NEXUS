import pytest
from fastapi.testclient import TestClient
from nexus.main import app
from nexus import resources

def test_agents(tmp_path,monkeypatch):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    with TestClient(app,base_url="http://127.0.0.1") as c:
        base="/api/v1/agents/tasks"
        assert c.get(base).status_code==401
        c.headers["Authorization"]="Bearer "+(tmp_path/"nexus/foundation/api-token").read_text()
        assert c.post(base,json={"agent":"unknown","goal":"test"}).status_code==422
        task=c.post(base,json={"agent":"planner","goal":"plan"}).json()["id"]
        result = c.post(base+"/"+task+"/run")
        assert result.status_code == 200, result.text
        assert result.json()["state"]=="completed"
        assert c.post(base+"/"+task+"/run").status_code==409
        task=c.post(base,json={"agent":"reviewer","goal":"review"}).json()["id"]
        assert c.post(base+"/"+task+"/cancel").status_code==200
        assert c.post(base+"/"+task+"/run").status_code==409
        c.post("/api/v1/guardian/stop")
        assert c.post(base,json={"agent":"planner","goal":"test"}).status_code==403
        c.post("/api/v1/guardian/resume")
        assert len(c.get(base).json())==2
