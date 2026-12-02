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
        assert request.url.host=="127.0.0.1" and "tools" not in body
        kinds = body["format"]["properties"]["tasks"]["items"]["anyOf"]
        assert {k["properties"]["kind"]["enum"][0] for k in kinds} == {"manual", "agent", "skill"}
        assert request.extensions["timeout"]["read"] == planning.PREVIEW_READ_TIMEOUT
        assert request.extensions["timeout"]["connect"] == 3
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
    assert len(calls)==1 and store.list(g)==[]


@pytest.mark.parametrize("mode", ["repair", "invalid_twice", "revoked", "tool_call"])
def test_preview_bounded_schema_repair(setup, monkeypatch, mode):
    store, _, skills = setup
    g = RuntimeGuardian(store.path, Policy(allowed=frozenset(ACTIONS | {"models.read", "chat.generate"})))
    valid = {"tasks":[task("review")], "plan":{"milestones":["review"]}}
    invalid = {"tasks":[{**task("review"), "kind":"invented"}], "plan":{}}
    calls = []
    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        assert body["format"]["type"] == "object" and "tools" not in body
        if len(calls) == 1:
            if mode == "revoked":
                g.set_stopped(True)
                g.set_stopped(False)
            if mode == "tool_call":
                return httpx.Response(200, json={"message":{"content":"{}", "tool_calls":[{}]}})
            return httpx.Response(200, json={"message":{"content":json.dumps(invalid)}})
        assert "previous preview was invalid" in body["messages"][-1]["content"]
        assert "invented" not in json.dumps(body["messages"])
        return httpx.Response(200, json={"message":{"content":json.dumps(invalid if mode == "invalid_twice" else valid)}})
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "admit", lambda _: None)
    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    if mode == "repair":
        result = asyncio.run(planning.preview(g, skills, store.path, "Review", "local"))
        assert result["tasks"] == valid["tasks"]
    else:
        with pytest.raises(PermissionError if mode == "revoked" else ValueError):
            asyncio.run(planning.preview(g, skills, store.path, "Review", "local"))
    assert len(calls) == (2 if mode in {"repair", "invalid_twice"} else 1)
    assert store.list(g) == []


def test_preview_schema_excludes_skill_without_catalog():
    schema = planning.preview_schema(False)
    kinds = schema["properties"]["tasks"]["items"]["anyOf"]
    assert {k["properties"]["kind"]["enum"][0] for k in kinds} == {"manual", "agent"}
    manual = next(k for k in kinds if k["properties"]["kind"]["enum"] == ["manual"])
    assert manual["properties"]["arguments"]["additionalProperties"] is False
    assert manual["properties"]["arguments"]["properties"] == {}


@pytest.mark.parametrize("mode", ["model", "incomplete"])
def test_preview_rejects_invalid_provider_envelope(setup, monkeypatch, mode):
    store, _, skills = setup
    g = RuntimeGuardian(store.path, Policy(allowed=frozenset(ACTIONS | {"models.read", "chat.generate"})))
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"model":"different" if mode == "model" else "local",
            "done": mode != "incomplete",
            "message":{"content":json.dumps({"tasks":[task("review")],"plan":{}})}})
    monkeypatch.setattr(planning, "models", AsyncMock(return_value=["local"]))
    monkeypatch.setattr(planning, "admit", lambda _: None)
    monkeypatch.setattr(planning, "client", lambda: httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(handler)))
    with pytest.raises(ValueError):
        asyncio.run(planning.preview(g, skills, store.path, "Review", "local"))
    assert len(calls) == 1 and store.list(g) == []
def test_preview_total_deadline_cancels_provider(setup,monkeypatch):
    store,_,skills=setup
    g=RuntimeGuardian(store.path,Policy(allowed=frozenset(ACTIONS|{"models.read","chat.generate"})))
    cancelled=[]
    async def handler(request):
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
