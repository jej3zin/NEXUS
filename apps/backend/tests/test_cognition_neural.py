import asyncio
import json
from contextlib import nullcontext
from unittest.mock import AsyncMock
import httpx
import pytest
from nexus import cognition_neural as module


class Guardian:
    lock=nullcontext()
    epoch=0

    def require(self,action):
        pass

    def status(self):
        return {"stopped":False}


@pytest.mark.parametrize("value",[
    {"method":"execute","payload":{}},
    {"method":"estimate","payload":{}},
    {"method":"evidence","payload":{"records":[]},"approve":True},
])
def test_invalid_proposal(value):
    with pytest.raises(ValueError):
        module.parse_proposal(value)


@pytest.mark.parametrize("revoke",[False,True])
def test_local_proposal(monkeypatch,tmp_path,revoke):
    g=Guardian()
    def handler(request):
        body=json.loads(request.content)
        assert request.url.host=="127.0.0.1" and "tools" not in body
        if revoke:
            g.epoch+=1
        return httpx.Response(200,json={"message":{"content":json.dumps({"method":"evidence","payload":{"records":[]}})}})
    monkeypatch.setattr(module,"models",AsyncMock(return_value=["local"]))
    monkeypatch.setattr(module,"admit",lambda _:None)
    monkeypatch.setattr(module,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    if revoke:
        with pytest.raises(PermissionError):
            asyncio.run(module.propose(g,tmp_path/"db","Question","local"))
    else:
        assert asyncio.run(module.propose(g,tmp_path/"db","Question","local"))["verified"] is False
