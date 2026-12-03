import asyncio
from types import SimpleNamespace
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from nexus.guardian import Policy, RuntimeGuardian
from nexus.model_router import ModelCatalog, hardware_budget, identity, route, validate_profile
from nexus import model_providers, model_router_api

ACTIONS={"models.read","models.configure","resources.read","guardian.stop","guardian.resume"}
MIB=1024*1024


def profile(name="small",digest="a"*64,**overrides):
    return dict({"name":name,"digest":digest,"tasks":["chat","planning"],"context_tokens":4096,
                 "quantization":"Q4_K_M","device":"cpu","ram_mib":1024,"vram_mib":0,
                 "quality":3,"latency":4},**overrides)


def installed(*profiles):
    return [{"name":p["name"],"digest":p["digest"],"size_bytes":100} for p in profiles]


@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"nexus.db"
    path.touch()
    g=RuntimeGuardian(path,Policy(allowed=frozenset(ACTIONS)))
    return ModelCatalog(path),g


def test_hardware_reserves_and_no_gpu_aggregation():
    result=hardware_budget({"ram":{"available":4096*MIB}},[
        {"total_mib":4096,"used_mib":1024},{"total_mib":2048,"used_mib":0}])
    assert result=={"ram_mib":3584,"vram_mib":2816}
    assert hardware_budget({"ram":None},[])=={"ram_mib":None,"vram_mib":None}


def test_selection_preference_and_stable_order():
    a=profile("small",quality=2,latency=5)
    b=profile("big","b"*64,quality=5,latency=2)
    budget={"ram_mib":4096,"vram_mib":None}
    assert route([a,b],installed(a,b),budget,"chat",2048,"speed")["selected"]["profile"]["name"]=="small"
    assert route([a,b],installed(a,b),budget,"chat",2048,"quality")["selected"]["profile"]["name"]=="big"
    assert route([a,b],installed(a,b),budget,"chat",2048,"balanced")==route([b,a],installed(a,b),budget,"chat",2048,"balanced")


@pytest.mark.parametrize("overrides,reason",[
    ({"tasks":["embedding"]},"capability"),
    ({"context_tokens":512},"context"),
    ({"ram_mib":8192},"ram"),
    ({"device":"gpu","vram_mib":4096},"vram"),
])
def test_rejections(overrides,reason):
    p=profile(**overrides)
    result=route([p],installed(p),{"ram_mib":4096,"vram_mib":2048},"chat",2048,"balanced")
    assert result["selected"] is None and result["rejected"][0]["reason"]==reason


def test_unknown_ram_and_replaced_digest():
    p=profile()
    assert route([p],installed(p),{"ram_mib":None,"vram_mib":None},"chat",1,"balanced")["selected"] is None
    assert route([p],installed(dict(p,digest="b"*64)),{"ram_mib":4096,"vram_mib":None},"chat",1,"balanced")["rejected"][0]["reason"]=="not_installed_or_digest_changed"


@pytest.mark.parametrize("overrides",[
    {"ram_mib":True},{"tasks":[[]]},{"tasks":["chat","chat"]},
    {"quantization":" "*200+"Q4"},{"device":"cpu","vram_mib":1},
    {"name":"https://example.com"},{"digest":"invalid"},{"quality":6},
])
def test_invalid_profile(overrides):
    # URL-shaped names are not allowed in the model-name contract.
    with pytest.raises(ValueError):
        validate_profile(profile(**overrides))


def test_catalog_revision_and_removal(setup):
    store,g=setup
    p=profile()
    with pytest.raises(PermissionError):
        store.save(g,p,installed(p),0,False)
    first=store.save(g,p,installed(p),0,True)
    assert first["revision"]==1
    with pytest.raises(ValueError):
        store.save(g,p,installed(p),0,True)
    assert ModelCatalog(store.path).list(g)[0]["profile"]==p
    assert store.remove(g,p["name"],p["digest"],1,True)["last_revision"]==2
    with pytest.raises(ValueError):
        store.save(g,p,installed(p),1,True)
    recreated=store.save(g,p,installed(p),2,True)
    assert recreated["revision"]==3
    with pytest.raises(ValueError):
        store.remove(g,p["name"],p["digest"],1,True)


@pytest.mark.parametrize("mode",["normal","duplicate","oversize"])
def test_provider_catalog(monkeypatch,mode):
    p=profile()
    row=dict(installed(p)[0],size=100,details={"quantization_level":"Q4_K_M"})
    def handler(request):
        assert str(request.url)=="http://127.0.0.1:11434/api/tags"
        assert request.method=="GET"
        if mode=="oversize":
            return httpx.Response(200,content=b"x"*1048577)
        return httpx.Response(200,json={"models":[row,row] if mode=="duplicate" else [row]})
    monkeypatch.setattr(model_providers,"client",lambda:httpx.AsyncClient(base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler)))
    if mode!="normal":
        with pytest.raises(ValueError):
            asyncio.run(model_providers.OllamaCatalog().installed())
    else:
        assert asyncio.run(model_providers.OllamaCatalog().installed())[0]["digest"]==p["digest"]


def test_api_permission_and_revocation(setup,monkeypatch):
    store,g=setup
    p=profile()
    calls=[]
    async def provider(self):
        calls.append(1)
        if len(calls)==2:
            g.set_stopped(True)
            g.set_stopped(False)
        return installed(p)
    monkeypatch.setattr(model_router_api.OllamaCatalog,"installed",provider)
    app=FastAPI()
    app.include_router(model_router_api.router)
    app.state.core=SimpleNamespace(guardian=g)
    app.state.model_catalog=store
    app.state.db=store.path
    with TestClient(app) as c:
        base="/api/v1/model-router"
        body={"profile":p,"expected_revision":0,"confirmed":False}
        assert c.post(base+"/profiles",json=body).status_code==403
        assert not calls
        assert c.post(base+"/profiles",json=dict(body,confirmed=True)).status_code==200
        assert c.get(base+"/catalog").status_code==403
        assert len(store.list(g))==1


@pytest.mark.parametrize("effective,expected", [
    ({"total":2048*MIB,"available":1536*MIB},1024),
    ({"total":2048*MIB,"available":256*MIB},0),
    (None,None),
    ({"total":1024*MIB,"available":2048*MIB},None),
])
def test_router_budget_respects_effective_memory(effective,expected):
    sample={"ram":{"total":8192*MIB,"available":4096*MIB},"effective_ram":effective}
    budget=hardware_budget(sample,[])
    assert budget["ram_mib"]==expected
    p=profile()
    selected=route([p],installed(p),budget,"chat",2048,"balanced")["selected"]
    assert (selected is not None)==(expected==1024)


def test_router_budget_ignores_invalid_gpu_samples():
    assert hardware_budget({"ram":{"available":4096*MIB}},[None,{"total_mib":0,"used_mib":0},{"total_mib":1024,"used_mib":2048}])["vram_mib"] is None
