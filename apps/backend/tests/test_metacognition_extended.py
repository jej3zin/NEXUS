import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from nexus.guardian import Policy, RuntimeGuardian
from nexus.learning import LearningStore
from nexus.cognition_store import CognitionStore
from nexus.metacognition import ReviewSessions
from nexus.metacognition_api import router
from nexus.metacognition_results import compare, inspect_target, correction_status
from nexus import metacognition_neural as neural


@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"nexus.db"
    path.touch()
    g=RuntimeGuardian(path,Policy(allowed=frozenset({
        "metacognition.review","learning.read","learning.write","cognition.read",
        "cognition.write","cognition.analyze","research.read","agents.read","projects.read",
        "models.read","chat.generate","guardian.stop","guardian.resume"})))
    return path,g,LearningStore(path)


def test_comparison_regressions():
    report=compare("alpha beta","beta gamma",[
        {"id":"a","literal":"alpha","required":True},
        {"id":"b","literal":"beta","required":False},
        {"id":"c","literal":"gamma","required":True}])
    assert report["baseline_matches"]==report["candidate_matches"]==2
    assert report["regressions"]==report["missing_required"]==["a"]
    assert report["verified"] is False


@pytest.mark.parametrize("criteria",[
    [],[{"id":"a","literal":"x","required":1}],
    [{"id":"a","literal":"","required":True}],
    [{"id":"a","literal":"x","required":True}]*2,
])
def test_invalid_comparison(criteria):
    with pytest.raises(ValueError):
        compare("a","b",criteria)


def test_agent_snapshot_permission_and_changes(setup):
    _,g,_=setup
    ident=str(uuid4())
    row={"id":ident,"state":"queued","result":None,"goal":"private"}
    agents=SimpleNamespace(get=lambda _:dict(row))
    first=inspect_target(g,agents,None,"agent",ident)
    assert first["issues"]==["agent_not_completed","missing_result"]
    assert "private" not in json.dumps(first)
    row.update(state="completed",result="answer")
    second=inspect_target(g,agents,None,"agent",ident)
    assert second["issues"]==[] and second["snapshot_digest"]!=first["snapshot_digest"]
    denied=RuntimeGuardian(g.path,Policy(allowed=frozenset({"metacognition.review"})))
    with pytest.raises(PermissionError):
        inspect_target(denied,agents,None,"agent",ident)


def test_project_snapshot_diagnostics(setup):
    _,g,_=setup
    ident=str(uuid4())
    row={"state":"completed","completed":1,"attempts_used":2,"plan":{"max_attempts":2},
         "tasks":[{"key":"a","state":"failed","result":None,"definition":{"depends_on":[]}},
                  {"key":"b","state":"completed","result":None,"definition":{"depends_on":["a"]}}]}
    def get(guardian,ident):
        guardian.require("projects.read")
        return row
    result=inspect_target(g,None,SimpleNamespace(get=get),"project",ident)
    assert {x["issue"] for x in result["issues"]}=={"failed","missing_result","unaccepted_dependency","inconsistent_completion"}
    assert result["verified"] is False


def test_correction_status_after_discard(setup):
    path,g,learning=setup
    sessions=ReviewSessions()
    ident=sessions.start(g,[],"normal","simple","high")["id"]
    proposal=sessions.correction(g,learning,ident,"Correction",True)
    sessions.discard(g,ident)
    assert correction_status(g,learning,proposal["id"])["state"]=="pending"
    # Minimal memory schema used by the existing LearningStore approval transaction.
    import sqlite3
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE memories (id TEXT PRIMARY KEY,content TEXT,source TEXT,created_at TEXT)")
    learning.review(proposal["id"],"approved","Checked")
    result=correction_status(g,learning,proposal["id"])
    assert result["state"]=="approved" and result["effectiveness_verified"] is False
    unrelated=learning.propose("correction","Other","user",0)
    with pytest.raises(KeyError):
        correction_status(g,learning,unrelated["id"])


@pytest.mark.parametrize("value",[
    {"issues":[],"limitations":[],"suggestion":"Review","execute":True},
    {"issues":["x"]*6,"limitations":[],"suggestion":"Review"},
    {"issues":[],"limitations":[],"suggestion":""},
])
def test_invalid_critique(value):
    with pytest.raises(ValueError):
        neural.parse_critique(value)


@pytest.mark.parametrize("mode",["valid","revoked","tool"])
def test_local_critique_boundary(setup,monkeypatch,mode):
    path,g,learning=setup
    calls=[]
    def handler(request):
        calls.append(request)
        payload=json.loads(request.content)
        assert request.url.host=="127.0.0.1" and "tools" not in payload
        if mode=="revoked":
            g.set_stopped(True)
            g.set_stopped(False)
        message={"content":json.dumps({"issues":[],"limitations":["Unverified"],"suggestion":"Review"})}
        if mode=="tool":
            message["tool_calls"]=[{"function":{"name":"run"}}]
        return httpx.Response(200,json={"message":message})
    monkeypatch.setattr(neural,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(neural,"admit",lambda _:None)
    monkeypatch.setattr(neural,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    if mode=="valid":
        assert asyncio.run(neural.critique(g,path,"Objective","Candidate","local"))["verified"] is False
    else:
        with pytest.raises(PermissionError if mode=="revoked" else ValueError):
            asyncio.run(neural.critique(g,path,"Objective","Candidate","local"))
    assert len(calls)==1 and learning.list()==[]


def test_stale_case_blocks_read_and_correction_not_discard(setup):
    path,g,learning=setup
    import sqlite3
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE memories (id TEXT PRIMARY KEY,content TEXT,source TEXT,created_at TEXT)")
    source=learning.propose("feedback","Source","user",0)
    learning.review(source["id"],"approved","Reviewed")
    cognition=CognitionStore(path)
    case=cognition.save(g,learning,None,"evidence",{"records":[]},
                        [{"kind":"learning","id":source["id"]}],"Checked",True)
    app=FastAPI()
    app.include_router(router)
    app.state.core=SimpleNamespace(guardian=g)
    app.state.db=path
    app.state.metacognition=ReviewSessions()
    app.state.learning=learning
    app.state.cognition=cognition
    app.state.research=SimpleNamespace(store=None)
    with TestClient(app) as client:
        base="/api/v1/metacognition/sessions"
        result=client.post(base,json={"entries":[],"priority":"normal","complexity":"simple","risk":"high","case_id":case["id"]})
        assert result.status_code==201,result.text
        url=base+"/"+result.json()["id"]
        assert client.get(url).status_code==200
        cognition.delete(g,case["id"],True)
        assert client.get(url).status_code==404
        assert client.post(url+"/correction",json={"note":"Correction","confirmed":True}).status_code==404
        assert client.delete(url).status_code==200
        assert len(learning.list())==1
