import asyncio
import json
from unittest.mock import AsyncMock
import httpx
import pytest
from nexus import project_planning as planning
from nexus.guardian import Policy, RuntimeGuardian
from test_projects import setup, task, skill_task, ACTIONS


@pytest.mark.parametrize("value",[
    {"tasks":[task("a",["a"])],"plan":{}},
    {"tasks":[skill_task()],"plan":{}},
    {"tasks":[task("a")],"plan":{"max_attempts":True}},
    {"tasks":[task("a")],"plan":{"milestones":["absent"]}},
    {"tasks":[task("a")],"plan":{"confirmed":True}},
    {"tasks":[task("a")],"plan":{},"execute":True},
])
def test_reject_invalid_preview(value):
    with pytest.raises(ValueError):
        planning.parse_preview(value,set())


@pytest.mark.parametrize("revoke",[False,True])
def test_local_preview_does_not_execute(setup,monkeypatch,revoke):
    store,_,skills=setup
    g=RuntimeGuardian(store.path,Policy(allowed=frozenset(ACTIONS|{"models.read","chat.generate"})))
    candidate={"tasks":[skill_task()],"plan":{"alternatives":["Manual review"],"risks":["Unverified result"],"assumptions":["Local model available"],"milestones":["execute"],"max_attempts":2}}
    calls=[]
    def handler(request):
        calls.append(request)
        body=json.loads(request.content)
        if request.url.path == "/api/show":
            assert body == {"model":"local"}
            return httpx.Response(200,json={})
        assert request.url.path == "/api/chat"
        assert request.url.host=="127.0.0.1" and "tools" not in body
        assert body["format"]==planning.preview_schema() and body["think"] is False
        assert body["format"]["required"]==["tasks","plan"]
        assert body["format"]["additionalProperties"] is False
        assert body["options"]["temperature"]==0
        instruction=body["messages"][0]["content"]
        assert "distinct exact task key strings copied from tasks" in instruction
        assert "Never duplicate a milestone" in instruction
        assert "use []" in instruction
        assert body["format"]["properties"]["plan"]["properties"]["milestones"]["maxItems"]==10
        assert request.extensions["timeout"] == {"connect":3,"read":240,"write":60,"pool":60}
        assert json.loads(body["messages"][-1]["content"])["catalog"][0]["slug"]=="normalize"
        if revoke:
            g.set_stopped(True)
            g.set_stopped(False)
        return httpx.Response(200,json={"message":{"content":json.dumps(candidate)}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"admit",lambda _:None)
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    if revoke:
        with pytest.raises(PermissionError):
            asyncio.run(planning.preview(g,skills,store.path,"Normalize","local"))
    else:
        result=asyncio.run(planning.preview(g,skills,store.path,"Normalize","local"))
        assert result["tasks"]==candidate["tasks"]
        assert result["plan"]["milestones"]==["execute"]
    assert [request.url.path for request in calls] == ["/api/show","/api/chat"] and store.list(g)==[]


def test_preview_total_deadline_cancels_provider(setup,monkeypatch):
    store,_,skills=setup
    g=RuntimeGuardian(store.path,Policy(allowed=frozenset(ACTIONS|{"models.read","chat.generate"})))
    cancelled=[]
    async def handler(request):
        if request.url.path == "/api/show":
            return httpx.Response(200,json={})
        assert request.url.path == "/api/chat"
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.append(True)
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"admit",lambda _:None)
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    assert planning.PREVIEW_TOTAL_TIMEOUT == 300
    monkeypatch.setattr(planning,"PREVIEW_TOTAL_TIMEOUT",0.1)
    with pytest.raises(TimeoutError):
        asyncio.run(planning.preview(g,skills,store.path,"Normalize","local"))
    assert cancelled == [True]
    assert not planning.generation.locked()
    assert store.list(g)==[]


@pytest.mark.parametrize("model,metadata,expected", [
    ("alias", {"remote_model":"external"}, ["/api/show"]),
    ("alias", {"remote_host":"https://example.invalid"}, ["/api/show"]),
    ("ALIAS:CLOUD", {}, []),
    ("alias", [], ["/api/show"]),
])
def test_planner_rejects_remote_model_before_sending_context(setup,monkeypatch,model,metadata,expected):
    store,_,skills=setup
    g=RuntimeGuardian(store.path,Policy(allowed=frozenset(ACTIONS|{"models.read","chat.generate"})))
    calls=[]
    def handler(request):
        calls.append(request.url.path)
        assert request.url.path=="/api/show"
        assert json.loads(request.content)=={"model":model}
        return httpx.Response(200,json=metadata)
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=[model]))
    monkeypatch.setattr(planning,"admit",lambda _:None)
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    with pytest.raises(PermissionError):
        asyncio.run(planning.preview(g,skills,store.path,"Private objective",model))
    assert calls==expected and store.list(g)==[]
    assert not planning.generation.locked()


@pytest.mark.parametrize("envelope,reason", [
    ({"model":"other"},"Unexpected model response"),
    ({"done":False},"Unexpected model response"),
    ({"done_reason":"length"},"Planner output token budget exhausted"),
])
def test_planner_rejects_unexpected_response_identity_or_completion(setup,monkeypatch,envelope,reason):
    store,_,skills=setup
    g=RuntimeGuardian(store.path,Policy(allowed=frozenset(ACTIONS|{"models.read","chat.generate"})))
    def handler(request):
        if request.url.path=="/api/show":
            return httpx.Response(200,json={})
        assert request.url.path=="/api/chat"
        return httpx.Response(200,json={**envelope,"message":{"content":json.dumps({"tasks":[task("a")],"plan":{}})}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"admit",lambda _:None)
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    with pytest.raises(ValueError,match=reason):
        asyncio.run(planning.preview(g,skills,store.path,"Private objective","local"))
    assert store.list(g)==[]
    assert not planning.generation.locked()


@pytest.mark.parametrize("milestones", [["unknown"], ["a","a"], ["Task A"], ["a","b"]+["a"]*9])
def test_preview_rejects_invalid_milestone_references(milestones):
    with pytest.raises(ValueError,match="Invalid milestones"):
        planning.parse_preview({"tasks":[task("a"),task("b")],"plan":{"milestones":milestones}},set())


@pytest.mark.parametrize("milestones", [[],["a"],["b","a"]])
def test_preview_preserves_valid_milestone_subset(milestones):
    candidate={"tasks":[task("a"),task("b")],"plan":{"milestones":milestones}}
    result=planning.parse_preview(candidate,set())
    assert result["plan"]["milestones"]==milestones
    assert result["tasks"]==candidate["tasks"]


def test_preview_schema_excludes_skill_without_catalog():
    def kinds(allow):
        items=planning.preview_schema(allow)["properties"]["tasks"]["items"]["anyOf"]
        return {item["properties"]["kind"]["enum"][0]:item["properties"]["arguments"] for item in items}
    assert set(kinds(False)) == {"manual","agent"}
    assert set(kinds(True)) == {"manual","agent","skill"}
    assert kinds(False)["manual"]["properties"] == {}
    assert kinds(False)["manual"]["additionalProperties"] is False
    assert set(kinds(True)["skill"]["required"]) == {"slug","version","text"}


@pytest.mark.parametrize("mode", ["repair","invalid_twice","revoked","tool_call","duplicate_keys"])
def test_ollama_preview_bounded_repair(setup, monkeypatch, mode):
    store, _, skills=setup
    g=RuntimeGuardian(store.path,Policy(allowed=frozenset(ACTIONS|{"models.read","chat.generate"})))
    valid={"tasks":[task("review")],"plan":{"milestones":["review"]}}
    invalid={"tasks":[{**task("review"),"kind":"private-marker"}],"plan":{}}
    calls=[]
    def handler(request):
        if request.url.path=="/api/show":
            return httpx.Response(200,json={})
        assert request.url.path=="/api/chat"
        body=json.loads(request.content)
        calls.append(body)
        assert body["format"]==planning.preview_schema(True) and "tools" not in body
        assert "private-marker" not in json.dumps(body["messages"])
        if len(calls)==1:
            if mode=="revoked":
                g.policy=Policy(allowed=g.policy.allowed-{"chat.generate"})
            if mode=="tool_call":
                return httpx.Response(200,json={"message":{"content":"{}","tool_calls":[{}]}})
            content=json.dumps(invalid)
            if mode=="duplicate_keys":
                content='{"tasks":[],"tasks":'+json.dumps(valid["tasks"])+',"plan":{}}'
            return httpx.Response(200,json={"message":{"content":content}})
        assert "previous preview was invalid" in body["messages"][-1]["content"]
        return httpx.Response(200,json={"message":{"content":json.dumps(invalid if mode=="invalid_twice" else valid)}})
    monkeypatch.setattr(planning,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning,"admit",lambda _:None)
    monkeypatch.setattr(planning,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    def run():
        return asyncio.run(planning.preview(g,skills,store.path,"Review","local"))
    if mode in {"repair","duplicate_keys"}:
        assert run()["tasks"]==valid["tasks"]
    else:
        with pytest.raises(PermissionError if mode=="revoked" else ValueError):
            run()
    assert len(calls)==(2 if mode in {"repair","invalid_twice","duplicate_keys"} else 1)
    assert store.list(g)==[]
    assert not planning.generation.locked()
