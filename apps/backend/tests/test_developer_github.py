"""GitHub adapter: no live network, real managed admission and local transactions."""
import asyncio
import json
import sqlite3
from contextlib import closing

import pytest

from nexus import developer_github as github
from nexus.developer import DeveloperStore
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile

REF="Example/Repo:issue:12"
URL="https://api.github.com/repos/example/repo/issues/12"
PAYLOAD={"url":URL,"number":12,"title":"Fix fixture","body":"Untrusted remote text",
         "state":"closed","approved":True,"merged":True}


@pytest.fixture
def adapter(profile,monkeypatch):
    root,_,owner,_=profile
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({github.NETWORK,github.IMPORT,github.EXPORT})))
    calls=[]
    payload=dict(PAYLOAD)
    class Transport:
        def __init__(self,endpoint):
            self.endpoint=endpoint
        async def request(self,guardian,approval):
            guardian.require(github.NETWORK,scope=self.endpoint,approval=approval)
            calls.append(self.endpoint)
            return dict(payload)
    monkeypatch.setattr(github,"ExternalTransport",Transport)
    return root,owner,guardian,calls,payload


def run(adapter,*,confirm=lambda *a:True,**kwargs):
    return github.operate(adapter[0],adapter[2],REF,confirm=confirm,**kwargs)


def test_offline_default_no_network(adapter):
    with pytest.raises(PermissionError,match="online"):
        run(adapter,confirm=lambda *a:pytest.fail("unexpected confirmation"))
    assert not adapter[3]


def test_network_refusal_no_request(adapter):
    with pytest.raises(PermissionError,match="network confirmation"):
        run(adapter,online=True,confirm=lambda *a:False)
    assert not adapter[3]


@pytest.mark.parametrize("value",["https://example.org/x","a/b:issue:0","a/b:issue:1?x=2",
                                  "a/b.:issue:1","a/../:issue:1","a/b:checks:HEAD"])
def test_reject_invalid_reference(value):
    with pytest.raises(ValueError):
        github.endpoint_for(value)


@pytest.mark.parametrize("kind,number,field,title_field",[
    ("issue",12,"number","title"),("review",12,"number","title"),("release",12,"id","name")])
def test_normalizes_only_bound_remote_metadata(kind,number,field,title_field):
    ref=f"Example/Repo:{kind}:{number}"
    payload={"url":github.endpoint_for(ref),field:number,title_field:"Local draft","body":"Text",
             "state":"closed","merged":True,"approved":True}
    result=github.normalize(ref,payload)
    assert set(result)=={"source","kind","title","body","sha256"}
    assert result["source"]==f"github:example/repo:{kind}:{number}"
    assert "untrusted" in result["body"] and result["body"].endswith("Text")
    assert result["sha256"]==github.digest(github.canonical({k:v for k,v in result.items() if k!="sha256"}))


@pytest.mark.parametrize("changes",[{"url":"https://example.org"},{"number":13},{"pull_request":{}},
                                     {"title":" "},{"body":"x"*15001},{"body":"bad\x1b"}])
def test_invalid_remote_data_rejected(changes):
    with pytest.raises(ValueError):
        github.normalize(REF,{**PAYLOAD,**changes})


def test_import_idempotent_no_overwrite_and_changed_snapshot(adapter):
    root,_,guardian,calls,payload=adapter
    result=run(adapter,online=True,import_draft=True)
    store=DeveloperStore(root/"nexus.db")
    key=result["id"]
    assert result["state"]=="draft" and result["imported"] is True
    assert result["authorization_to_execute"] is False
    store.change(key,"open","")
    again=run(adapter,online=True,import_draft=True)
    assert again["id"]==key and again["state"]=="open" and again["imported"] is False
    payload["title"]="Changed remotely"
    with pytest.raises(ValueError,match="snapshot differs"):
        run(adapter,online=True,import_draft=True)
    assert store.list()[0]["title"]==PAYLOAD["title"]
    assert len(store.history(key))==2 and not guardian.approvals
    assert calls==[URL]*3
    with closing(sqlite3.connect(root/"nexus.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM developer_review_refs").fetchone()[0]==0


def test_decline_import_after_read_leaves_no_records(adapter):
    answers=iter([True,False])
    with pytest.raises(PermissionError,match="draft confirmation"):
        run(adapter,online=True,import_draft=True,confirm=lambda *a:next(answers))
    assert adapter[3]==[URL]
    assert DeveloperStore(adapter[0]/"nexus.db").list()==[]


def test_revocation_during_import_confirmation(adapter):
    answers=[]
    def confirm(*args):
        answers.append(args)
        if len(answers)==2:
            adapter[1].set_stopped(True)
            adapter[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        run(adapter,online=True,import_draft=True,confirm=confirm)
    assert DeveloperStore(adapter[0]/"nexus.db").list()==[]


def test_revocation_during_network_cancels_task(adapter,monkeypatch):
    cancelled=[]
    class Slow:
        def __init__(self,endpoint):
            self.endpoint=endpoint
        async def request(self,guardian,approval):
            guardian.require(github.NETWORK,scope=self.endpoint,approval=approval)
            adapter[1].set_stopped(True)
            adapter[1].set_stopped(False)
            try:
                await asyncio.sleep(10)
            finally:
                cancelled.append(True)
    monkeypatch.setattr(github,"ExternalTransport",Slow)
    with pytest.raises(PermissionError):
        run(adapter,online=True,import_draft=True)
    assert cancelled==[True]
    assert DeveloperStore(adapter[0]/"nexus.db").list()==[]


def test_inspect_and_export_without_import(adapter):
    result=run(adapter,online=True)
    assert result["authorization_to_execute"] is False
    store=DeveloperStore(adapter[0]/"nexus.db")
    assert store.list()==[]
    key=store.create("issue","Local only","No publication")
    output=github.export_local(adapter[0],adapter[2],key,lambda *a:True)
    assert output["record"]["title"]=="Local only"
    assert output["published_remotely"] is False and output["authorization_to_execute"] is False
    assert adapter[3]==[URL]


def test_checks_bound_to_commit_and_not_local_evidence():
    head="a"*40
    ref=f"Example/Repo:checks:{head}"
    run={"id":1,"head_sha":head,"url":github.ORIGIN+"/repos/example/repo/check-runs/1",
         "name":"CI","status":"completed","conclusion":"success"}
    result=github.normalize(ref,{"total_count":2,"check_runs":[run]})
    assert result["complete"] is False and result["verified_local_tests"] is False
    assert result["authorization_to_execute"] is False
    with pytest.raises(ValueError):
        github.normalize(ref,{"total_count":1,"check_runs":[{**run,"head_sha":"b"*40}]})


def test_checks_cannot_be_imported(adapter):
    with pytest.raises(ValueError):
        github.operate(adapter[0],adapter[2],"example/repo:checks:"+"a"*40,
                       online=True,import_draft=True,confirm=lambda *a:pytest.fail("unexpected"))
    assert not adapter[3]


def test_cli_offline_and_invalid_never_open_managed_profile(monkeypatch):
    monkeypatch.setattr(github,"open_managed_controller",lambda *a:pytest.fail("opened profile"))
    assert github.main(["inspect",REF])==1
    assert github.main(["import","https://example.org","--online"])==1
    assert github.main(["export","bad"])==1


@pytest.mark.parametrize("case",["success","redirect","oversized","compressed"])
def test_real_transport_contract_with_mock_http(profile,monkeypatch,case):
    import httpx
    from nexus import integration_transport
    root,_,owner,_=profile
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({github.NETWORK})))
    calls=[]
    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"x"*65537 if case=="oversized" else json.dumps(PAYLOAD).encode()
    def handle(request):
        calls.append(request)
        assert request.method=="GET" and str(request.url)==URL
        assert "authorization" not in request.headers
        assert request.headers["accept-encoding"]=="identity"
        if case=="redirect":
            return httpx.Response(302,headers={"location":"https://example.org/"})
        headers={"content-type":"application/json"}
        if case=="compressed":
            headers["content-encoding"]="gzip"
        return httpx.Response(200,headers=headers,stream=Body())
    original=httpx.AsyncClient
    def client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original(transport=httpx.MockTransport(handle),**kwargs)
    monkeypatch.setattr(integration_transport.httpx,"AsyncClient",client)
    if case=="success":
        assert github.operate(root,guardian,REF,online=True,confirm=lambda *a:True)["source"]=="github:example/repo:issue:12"
    else:
        with pytest.raises((ValueError,httpx.HTTPError)):
            github.operate(root,guardian,REF,online=True,confirm=lambda *a:True)
    assert len(calls)==1 and not guardian.approvals
    assert DeveloperStore(root/"nexus.db").list()==[]


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("action", [github.NETWORK, github.IMPORT, github.EXPORT])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_scoped_github_policy_required(adapter, monkeypatch, action, replacement, phase):
    root, _, guardian, calls, _ = adapter
    store = DeveloperStore(root/"nexus.db")
    key = store.create("issue", "Fixture", "Local only") if action == github.EXPORT else None
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(action)
        guardian.policy = Policy(allowed=frozenset(allowed),
            approval_required=frozenset({github.NETWORK,github.IMPORT,github.EXPORT}-{action}))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(name, **kwargs):
            require(name, **kwargs)
            if name == action:
                revoke()
        monkeypatch.setattr(guardian,"require",changed)
    with pytest.raises(PermissionError, match="approval policy changed"):
        if action == github.EXPORT:
            github.export_local(root,guardian,key,lambda *a:True)
        else:
            run(adapter,online=True,import_draft=action == github.IMPORT)
    assert len(store.list()) == int(key is not None)
    if action == github.EXPORT or phase == "entry":
        assert not calls
