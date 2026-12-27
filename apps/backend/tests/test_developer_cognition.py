"""Cognitive proposals are inert and tied to exact source/model identity."""
import asyncio
import tarfile
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from nexus import developer_cognition as cognition, developer_api, developer_patch as patch
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.main import app
from test_developer_access import profile
from test_developer_import import archive

PATH="apps/backend/nexus/agenda_events.py"
OTHER="apps/desktop/src/audioSpectrum.ts"
PROTECTED="apps/backend/nexus/guardian.py"
MODEL="qwen3:4b"
DIGEST="a"*64
IDENT=MODEL+"@"+DIGEST
TOKEN="b"*64
HEADERS={"Authorization":"Bearer "+TOKEN}
DIFF=f"diff --git a/{PATH} b/{PATH}\n--- a/{PATH}\n+++ b/{PATH}\n@@ -1 +1 @@\n-old\n+new\n"


class Catalog:
    revision=1
    def list(self,guardian):
        guardian.require("models.read")
        return [{"identity":IDENT,"revision":self.revision,"profile":{"tasks":["coding"]}}]


@pytest.fixture
def prepared(profile,tmp_path):
    root,_,owner,_=profile
    importer=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute"}),approval_required=frozenset({IMPORT_ACTION})))
    source=tmp_path/"cognition.tar"
    sha=archive(source,[(p,tarfile.REGTYPE,b"old\n") for p in (PATH,OTHER,PROTECTED)])
    stage_import(root,importer,"original",source,sha,confirm=lambda _:True)
    receipt=patch.digest((root/"source-imports/original/receipt.json").read_bytes())
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.read",*cognition.PERMISSIONS})))
    return root,owner,guardian,Catalog(),dict(source="original",receipt=receipt,
        paths=[PATH],goal="Correct the reviewed fixture",name=MODEL,digest=DIGEST,confirmed=True)


def inference(text=DIFF,**extra):
    async def infer(*args,**kwargs):
        return {"text":text,"identity":IDENT,"provider":"ollama",**extra}
    return infer


def invoke(prepared,infer=None,**changes):
    root,_,guardian,catalog,request=prepared
    return asyncio.run(cognition.propose(root,guardian,catalog,
        **{**request,**changes},infer=infer or inference()))


def test_direct_proposal_rejected_while_g6_reserved(prepared):
    from nexus.inference_reservation import InferenceBusy, endurance_reservation

    root = prepared[0]
    calls = []

    async def infer(*args, **kwargs):
        calls.append(True)
        return await inference()()

    with endurance_reservation(root.parents[3], "e"*32) as (_, finish):
        with pytest.raises(InferenceBusy):
            invoke(prepared, infer)
        assert not calls
        finish(cleanup_verified=True)

    assert invoke(prepared, infer)["state"] == "proposal"
    assert calls == [True]


@pytest.mark.parametrize("fail", [False, True])
def test_direct_proposal_holds_and_releases_inference_lease(prepared, fail):
    from nexus.inference_reservation import InferenceBusy, endurance_reservation

    managed = prepared[0].parents[3]

    async def infer(*args, **kwargs):
        with pytest.raises(InferenceBusy):
            with endurance_reservation(managed, "f"*32):
                pytest.fail("G6 acquired lease during Developer inference")
        if fail:
            raise RuntimeError("Synthetic inference failure")
        return await inference()()

    if fail:
        with pytest.raises(RuntimeError, match="Synthetic inference failure"):
            invoke(prepared, infer)
    else:
        assert invoke(prepared, infer)["state"] == "proposal"

    with endurance_reservation(managed, "f"*32) as (_, finish):
        finish(cleanup_verified=True)


def test_exact_proposal_no_write_and_no_authority(prepared):
    root,_,guardian,_,request=prepared
    calls=[]
    async def infer(*args,**kwargs):
        calls.append((args,kwargs))
        return await inference()()
    result=invoke(prepared,infer)
    assert result["state"]=="proposal" and result["patch"]==DIFF
    assert result["source_written"] is False and result["tests_executed"] is False
    assert result["authorization_to_execute"] is False
    assert result["patch_sha256"]==patch.digest(DIFF.encode())
    assert result["model_output_sha256"]==result["patch_sha256"]
    assert result["final_lf_appended"] is False
    assert result["source_receipt_sha256"]==request["receipt"]
    assert result["changes"]==[{"path":PATH,"before_sha256":patch.digest(b"old\n"),"after_sha256":patch.digest(b"new\n")}]
    assert result["proposal_sha256"]==patch.digest(cognition.canonical({k:v for k,v in result.items() if k not in {"patch","proposal_sha256"}}))
    assert calls[0][0][4]=="coding" and calls[0][0][-1]==1
    assert calls[0][1]=={"pinned":IDENT,"response_contract":"developer-edits-v1"}
    assert (root/"source-imports/original/source"/PATH).read_bytes()==b"old\n"
    assert not (root/"workspaces").exists()
    assert not guardian.approvals


@pytest.mark.parametrize("change",[
    {"confirmed":False},{"paths":[PROTECTED]},{"paths":["../other.py"]},
    {"paths":[PATH,PATH]},{"name":"qwen:cloud"},{"receipt":"0"*64},
    {"goal":" "},{"paths":[]},
])
def test_invalid_or_unreviewed_scope_never_calls_model(prepared,change):
    async def denied(*args,**kwargs):
        pytest.fail("Model called before admission")
    with pytest.raises((ValueError,PermissionError)):
        invoke(prepared,denied,**change)


@pytest.mark.parametrize("output",[
    "NO_PATCH",DIFF.replace("-old","-wrong"),DIFF.replace(PATH,OTHER),
    DIFF.replace(PATH,PROTECTED),DIFF+"extra\n",
    f"diff --git a/{PATH} b/{PATH}\ndeleted file mode 100644\n--- a/{PATH}\n+++ /dev/null\n@@ -1 +0,0 @@\n-old\n",
])
def test_model_cannot_escape_scope_or_fabricate_patch(prepared,output):
    with pytest.raises((ValueError,PermissionError)):
        invoke(prepared,inference(output))


@pytest.mark.parametrize("extra",[{"identity":"different"},{"provider":"remote"}])
def test_model_identity_mismatch(prepared,extra):
    with pytest.raises(ValueError):
        invoke(prepared,inference(**extra))


def test_model_profile_revision_changed(prepared):
    async def changed(*args,**kwargs):
        prepared[3].revision+=1
        return await inference()()
    with pytest.raises(PermissionError,match="profile changed"):
        invoke(prepared,changed)


def test_source_changed_during_generation(prepared):
    async def changed(*args,**kwargs):
        (prepared[0]/"source-imports/original/source"/PATH).write_bytes(b"changed\n")
        return await inference()()
    with pytest.raises(PermissionError):
        invoke(prepared,changed)


def test_guardian_revocation_cancels_pending_generation(prepared):
    cancelled=[]
    async def revoked(*args,**kwargs):
        try:
            prepared[1].set_stopped(True)
            prepared[1].set_stopped(False)
            await asyncio.sleep(10)
        finally:
            cancelled.append(True)
    with pytest.raises(PermissionError):
        invoke(prepared,revoked)
    assert cancelled==[True]


def test_context_limit_never_truncates():
    request={"paths":[PATH],"goal":"Fix"}
    with pytest.raises(ValueError,match="context"):
        cognition.prompt_for(request,{PATH:b"x"*5000+b"\n"},4096,512)


def test_http_boundary_and_no_execution(prepared,monkeypatch):
    from contextlib import closing
    from starlette.datastructures import State

    root,_,guardian,catalog,request=prepared
    original_state=app.state
    isolated_state=State({
        "db":root/"nexus.db",
        "core":SimpleNamespace(guardian=guardian),
        "model_catalog":catalog,
        "session_mode":"offline",
        "token":TOKEN,
    })
    # Replace the entire State object once; never stack attribute undo
    # operations on Starlette's dynamic attribute mapping.
    with monkeypatch.context() as scoped:
        scoped.setattr(app,"state",isolated_state)
        scoped.setattr(cognition,"generate_local",inference())
        with closing(TestClient(app,base_url="http://localhost")) as client:
            url="/api/v1/developer/proposals"
            assert client.post(url,json=request).status_code==401
            assert client.post(url,json={**request,"confirmed":False},headers=HEADERS).status_code==403
            assert client.post(url,json={**request,"execute":True},headers=HEADERS).status_code==422
            result=client.post(url,json=request,headers=HEADERS)
            assert result.status_code==200,result.text
            assert result.headers["cache-control"]=="no-store"
            assert result.json()["authorization_to_execute"] is False
            isolated_state.session_mode="private"
            assert client.post(url,json=request,headers=HEADERS).status_code==403
    assert app.state is original_state


def test_proposal_to_new_draft_requires_separate_human_confirmation(prepared):
    root,owner,_,_,request=prepared
    result=invoke(prepared)
    raw=result["patch"].encode("utf-8")
    controller=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.execute"}),approval_required=frozenset({patch.ACTION})))
    with pytest.raises(PermissionError):
        patch.stage_patch(root,controller,request["source"],"candidate",raw,
                          request["receipt"],result["patch_sha256"],confirm=lambda _:False)
    assert not (root/"source-imports/candidate").exists()
    receipt=patch.stage_patch(root,controller,request["source"],"candidate",raw,
                         request["receipt"],result["patch_sha256"],confirm=lambda _:True)
    assert receipt["state"]=="prepared" and receipt["executable"] is False
    assert receipt["patch_sha256"]==result["patch_sha256"]
    assert (root/"source-imports/candidate/source"/PATH).read_bytes()==b"new\n"
    assert (root/"source-imports/original/source"/PATH).read_bytes()==b"old\n"
    assert not (root/"workspaces").exists()


@pytest.mark.parametrize("structured",[False,True])
def test_real_router_and_ollama_contract_with_mock_transport(prepared,monkeypatch,structured):
    import json
    import httpx
    from nexus import model_router_runtime as runtime, model_providers
    root,_,guardian,catalog,request=prepared
    def reviewed(g):
        g.require("models.read")
        return [{"identity":IDENT,"revision":1,"profile":{
            "name":MODEL,"digest":DIGEST,"tasks":["coding"],"context_tokens":4096,
            "quantization":"Q4","device":"cpu","ram_mib":512,"vram_mib":0,
            "quality":3,"latency":3}}]
    monkeypatch.setattr(catalog,"list",reviewed)
    monkeypatch.setattr(runtime,"snapshot",lambda _:{"ram":{"available":4096*1024**2}})
    monkeypatch.setattr(runtime,"gpu_snapshot",lambda:[])
    monkeypatch.setattr(runtime,"generation",asyncio.Semaphore(1))
    calls=[]
    def handler(req):
        assert req.url.host=="127.0.0.1" and req.url.port==11434
        calls.append(req.url.path)
        if req.url.path=="/api/tags":
            return httpx.Response(200,json={"models":[{"name":MODEL,"digest":DIGEST,"size":1024}]})
        if req.url.path=="/api/show":
            return httpx.Response(200,json={"capabilities":["completion"]})
        assert req.url.path=="/api/chat"
        body=json.loads(req.content)
        assert body["model"]==MODEL and body["stream"] is False and body["keep_alive"]==0
        assert not body.get("tools") and body["options"]["num_predict"]==512
        schema=body["format"]
        assert schema["required"]==["edits"] and schema["additionalProperties"] is False
        items=schema["properties"]["edits"]["items"]
        assert items["required"]==["path","old","new"] and items["additionalProperties"] is False
        assert schema["properties"]["edits"]["maxItems"]==2
        assert PATH in body["messages"][0]["content"] and PROTECTED not in body["messages"][0]["content"]
        return httpx.Response(200,json={"model":MODEL,"done":True,"message":{"content":replacement() if structured else DIFF}})
    def client():
        return httpx.AsyncClient(base_url="http://127.0.0.1:11434",
                                 transport=httpx.MockTransport(handler),trust_env=False,follow_redirects=False)
    monkeypatch.setattr(runtime,"client",client)
    monkeypatch.setattr(model_providers,"client",client)
    if structured:
        result=asyncio.run(cognition.propose(root,guardian,catalog,**request))
        assert patch.apply_exact(result["patch"].encode(),{PATH:b"old\n"},lambda:None)=={PATH:b"new\n"}
        assert result["output_format"]=="exact-replacement-v1"
        assert result["authorization_to_execute"] is False
    else:
        with pytest.raises(ValueError,match="Expected structured"):
            asyncio.run(cognition.propose(root,guardian,catalog,**request))
    assert calls.count("/api/chat")==1 and calls.count("/api/tags")>=2


def test_missing_final_lf_normalized_and_both_digests_bound(prepared):
    original=DIFF[:-1]
    result=invoke(prepared,inference(original))
    assert result["patch"]==DIFF
    assert result["final_lf_appended"] is True
    assert result["model_output_sha256"]==patch.digest(original.encode())
    assert result["patch_sha256"]==patch.digest(DIFF.encode())
    assert result["proposal_sha256"]==patch.digest(cognition.canonical({
        k:v for k,v in result.items() if k not in {"patch","proposal_sha256"}}))


@pytest.mark.parametrize("invalid",[
    DIFF.rsplit("+new",1)[0].rstrip("\n"),
    DIFF[:-1]+"\r",
    "```diff\n"+DIFF.rstrip("\n")+"\n```",
    DIFF.replace(PATH,PROTECTED)[:-1],
    DIFF.replace("-old","-wrong")[:-1],
    DIFF[:-1]+"\x00",
    "x"*cognition.MAX_DIFF_BYTES,
])
def test_final_lf_does_not_repair_or_admit_invalid_patch(prepared,invalid):
    with pytest.raises((ValueError,PermissionError)):
        invoke(prepared,inference(invalid))


def replacement(old="old",new="new",path=PATH):
    return cognition.canonical({"edits":[{"path":path,"old":old,"new":new}]}).decode()


def test_exact_replacement_compiles_verified_patch(prepared):
    text=replacement()
    result=invoke(prepared,inference(text))
    assert result["output_format"]=="exact-replacement-v1"
    assert result["final_lf_appended"] is False
    assert result["model_output_sha256"]==patch.digest(text.encode())
    raw=result["patch"].encode()
    assert result["patch_sha256"]==patch.digest(raw)
    assert patch.apply_exact(raw,{PATH:b"old\n"},lambda:None)=={PATH:b"new\n"}
    assert result["authorization_to_execute"] is False
    assert result["proposal_sha256"]==patch.digest(cognition.canonical({
        k:v for k,v in result.items() if k not in {"patch","proposal_sha256"}}))


@pytest.mark.parametrize("text",[
    replacement(old="wrong"),replacement(old="old",new="old"),
    replacement(path=PROTECTED),replacement(path=OTHER),
    replacement(new="new\n\n"),replacement(new="new\r"),
    replacement(old=""),replacement(new=""),
    '{"edits":[]}', '{"edits":[],"edits":[]}', '{"edits":[],"execute":true}',
    '{"edits":[{"path":null,"old":"old","new":"new"}]}',
    '{"edits":[{"path":"'+PATH+'","old":"old","new":"new","extra":true}]}',
    cognition.canonical({"edits":[{"path":PATH,"old":"old","new":"new"}]*2}).decode(),
])
def test_replacement_rejects_invalid_or_unapproved_input(prepared,text):
    with pytest.raises((ValueError,PermissionError)):
        invoke(prepared,inference(text))


def test_replacement_refuses_ambiguous_old_block():
    with pytest.raises(ValueError,match="ambiguous"):
        cognition.exact_proposal(replacement(),{PATH:b"old\nold\n"},[PATH],lambda:None)


def test_replacement_preserves_exact_indentation_and_surroundings():
    before=b"def f(x):\n    return x - 1\n"
    text=replacement("    return x - 1","    return x + 1")
    raw,changes,meta=cognition.exact_proposal(text,{PATH:before},[PATH],lambda:None)
    assert changes=={PATH:b"def f(x):\n    return x + 1\n"}
    assert patch.apply_exact(raw,{PATH:before},lambda:None)==changes
    assert meta["output_format"]=="exact-replacement-v1"
    with pytest.raises(ValueError):
        cognition.exact_proposal(replacement("return x - 1","return x + 1"),{PATH:before},[PATH],lambda:None)


def test_replacement_multiple_lines_and_files():
    files={PATH:b"head\nold\nnext\ntail\n",OTHER:b"before\n"}
    text=cognition.canonical({"edits":[
        {"path":OTHER,"old":"before","new":"after"},
        {"path":PATH,"old":"old\nnext","new":"fixed"},
    ]}).decode()
    raw,changes,_=cognition.exact_proposal(text,files,[PATH,OTHER],lambda:None)
    assert changes=={PATH:b"head\nfixed\ntail\n",OTHER:b"after\n"}
    assert patch.apply_exact(raw,files,lambda:None)==changes


def test_single_line_terminators_compile_without_changing_source_semantics(prepared):
    result=invoke(prepared,inference(replacement(old="old\n",new="new\n")))
    assert patch.apply_exact(result["patch"].encode(),{PATH:b"old\n"},lambda:None)=={PATH:b"new\n"}
    with pytest.raises(ValueError):
        invoke(prepared,inference(replacement(old="old\n",new="old")))


def test_incomplete_structured_model_output_still_rejected(prepared):
    text=cognition.canonical({"edits":[{"path":PATH,"old":"old\n"}]}).decode()
    with pytest.raises(ValueError,match="fields"):
        invoke(prepared,inference(text))


def indexed_edit(line=2,new="    fixed",path=PATH):
    return cognition.canonical({"edits":[{"path":path,"line":line,"new":new}]}).decode()


def test_indexed_edit_uses_exact_snapshot_position_and_roundtrip():
    before=b"    old\n    old\n    tail\n"
    raw,changes,meta=cognition.exact_proposal(indexed_edit(),{PATH:before},[PATH],
                                               lambda:None,indexed=True)
    assert changes=={PATH:b"    old\n    fixed\n    tail\n"}
    assert b"@@ -2,1 +2,1 @@\n-    old\n+    fixed\n" in raw
    assert patch.apply_exact(raw,{PATH:before},lambda:None)==changes
    assert meta["output_format"]=="indexed-line-v1"
    assert meta["model_output_sha256"]==patch.digest(indexed_edit().encode())


@pytest.mark.parametrize("raw",[
    indexed_edit(line=0),indexed_edit(line=4),indexed_edit(line=True),
    indexed_edit(line=2.0),indexed_edit(line="2"),indexed_edit(new="    old"),
    indexed_edit(new="fixed"),indexed_edit(new="    fixed\n"),
    indexed_edit(new="    fixed\n    other"),indexed_edit(new="    fixed\r"),
    indexed_edit(new="    "),indexed_edit(path=PROTECTED),
    replacement(), '{"edits":[]}', '{"edits":[],"edits":[]}',
    cognition.canonical({"edits":[{"path":PATH,"line":1,"new":"    fixed"},
                                  {"path":PATH,"line":2,"new":"    fixed"}]}).decode(),
])
def test_indexed_edit_rejects_invalid_or_unapproved_input(raw):
    with pytest.raises((ValueError,PermissionError)):
        cognition.exact_proposal(raw,{PATH:b"    old\n    old\n    tail\n"},
                                  [PATH],lambda:None,indexed=True)


def test_indexed_prompt_numbers_exact_lines_and_preserves_advisory():
    import json
    files={PATH:b"def f():\n    return 1\n"}
    request={"paths":[PATH],"goal":"Fix"}
    context={"entries":[{"advisory":"Check current source."}]}
    prompt=cognition.prompt_for(request,files,4096,512,experience_context=context,indexed=True)
    data=json.loads(prompt.split("\n")[-1])
    assert data["files"][PATH]=="1: def f():\n2:     return 1"
    assert data["approved_experience"]==["Check current source."]
    assert "Do not return old" in prompt
    assert "Copy old verbatim" not in prompt
    with pytest.raises(ValueError,match="context budget"):
        cognition.prompt_for(request,files,256,128,experience_context=context,indexed=True)


def target_response(body="fixed"):
    return cognition.canonical({"new":body}).decode("ascii")


def test_target_body_compiles_only_reviewed_line_and_preserves_indentation():
    before=b"head\n\t  old\n\t  old\ntail\n"
    raw,changes,meta=cognition.exact_proposal(target_response(),{PATH:before},[PATH],
                                              lambda:None,target_line=3)
    assert changes=={PATH:b"head\n\t  old\n\t  fixed\ntail\n"}
    assert b"@@ -3,1 +3,1 @@\n-\t  old\n+\t  fixed\n" in raw
    assert patch.apply_exact(raw,{PATH:before},lambda:None)==changes
    assert meta["output_format"]=="target-line-v1"
    assert meta["model_output_sha256"]==patch.digest(target_response().encode())


@pytest.mark.parametrize("line,raw",[
    (0,target_response()),(4,target_response()),(True,target_response()),
    (2.0,target_response()),(1,target_response()),
    (2,target_response("old")),(2,target_response(" fixed")),
    (2,target_response("fixed ")),(2,target_response("fixed\n")),
    (2,target_response("fixed\r")),(2,target_response("")),
    (2,target_response(None)),(2,'{"new":"fixed","line":3}'),
    (2,'{"new":"fixed","new":"other"}'),(2,indexed_edit()),
])
def test_targeted_contract_rejects_wrong_scope_or_body(line,raw):
    with pytest.raises((ValueError,PermissionError)):
        cognition.exact_proposal(raw,{PATH:b"\n    old\n    tail\n"},[PATH],
                                  lambda:None,target_line=line)


def test_targeted_prompt_identifies_body_without_supplying_solution():
    import json
    source={PATH:b"head\n    old\n    after\n"}
    request={"paths":[PATH],"goal":"Fix target"}
    context={"entries":[{"advisory":"Check current source."}]}
    prompt=cognition.prompt_for(request,source,4096,512,experience_context=context,target_line=2)
    payload=json.loads(prompt.split("\n")[-1])
    assert payload=={"goal":"Fix target","target":"old","before":["head"],
                     "after":["    after"],"approved_experience":["Check current source."]}
    assert "only new" in prompt
    assert cognition.reviewed_target(source,[PATH],2)=={
        "path":PATH,"line":2,"source_sha256":patch.digest(source[PATH]),
        "line_sha256":patch.digest(b"    old")}
    with pytest.raises(ValueError,match="one reviewed"):
        cognition.reviewed_target({**source,OTHER:b"old\n"},[PATH,OTHER],2)
    with pytest.raises(ValueError,match="trailing whitespace"):
        cognition.reviewed_target({PATH:b"old \n"},[PATH],1)


@pytest.mark.parametrize("output,reason", [
    ('{"edits":[]}', "no_edits"),
    ('{"edits":null}', None),
    ('{"edits":{}}', None),
    ('{"edits":[],"extra":true}', None),
    ('{"edits":[],"edits":[]}', None),
])
def test_only_exact_empty_edit_envelope_is_retryable(prepared, output, reason):
    with pytest.raises(cognition.ProposalRejected) as exc:
        invoke(prepared, inference(output), observe_rejection=True)
    assert exc.value.observation.get("rejection_reason") == reason
    assert exc.value.observation["model_output_sha256"] == patch.digest(output.encode())
    assert exc.value.observation["source_receipt_sha256"] == prepared[4]["receipt"]
    assert not (prepared[0] / "source-imports/candidate").exists()
    assert not (prepared[0] / "workspaces").exists()
    if reason:
        assert "no edits" in cognition.retry_goal(prepared[4]["goal"], reason)
