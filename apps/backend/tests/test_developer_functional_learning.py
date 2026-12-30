"""Functional evidence contract, review boundary and advisory retrieval."""
from contextlib import closing
import sqlite3

import pytest

from nexus import developer_functional_learning as functional
from nexus import developer_cognition as cognition, developer_learning as learning
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.learning import LearningStore
from test_developer_access import profile
from test_developer_cognition import prepared, PATH
from test_developer_learning import invoke, memory_count


@pytest.fixture
def evidence_fixture(prepared):
    root,owner,_,catalog,request=prepared
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.read","learning.read","learning.write","memory.read",*cognition.PERMISSIONS}),
        approval_required=frozenset({learning.ACTION,functional.ACTION})))
    result=invoke((root,owner,guardian,catalog,request))
    obs=result["observation"]
    evidence={"version":1,"task":"coding","outcome":"later_candidate_validated",
        "functional_validation":True,"causality_proven":False,
        "integration_allowed":False,"network_allowed":False,
        "trusted_sha":"a"*40,"base_sha":"b"*40,"head_sha":"c"*40,
        "controller_sha256":"d"*64,"failed_report_sha256":"e"*64,
        "validated_report_sha256":"f"*64,"failed_unit":"nexus-validation-"+"1"*32+".service",
        "validated_unit":"nexus-validation-"+"2"*32+".service","failed_check":"frontend",
        "artifact_sha256":"3"*64,"observation_id":result["learning"]["id"],
        "paths":[PATH],**{k:obs[k] for k in ("proposal_sha256","patch_sha256",
            "source_receipt_sha256","model_identity","model_profile_sha256")}}
    return root,owner,guardian,evidence


def record(fixture,*,confirm=lambda *_:True,recheck=lambda:None,changes=None):
    root,_,guardian,evidence=fixture
    return functional.publish_verified(root,guardian,{**evidence,**(changes or {})},
                                       confirm=confirm,recheck=recheck)


def context(fixture):
    root,_,guardian,evidence=fixture
    return functional.approved_context(root,guardian,model_identity=evidence["model_identity"],
                                      paths=evidence["paths"])


def test_functional_review_and_reuse_only_after_approval(evidence_fixture):
    root,_,_,evidence=evidence_fixture
    calls=[]
    baseline=memory_count(root)
    result=record(evidence_fixture,recheck=lambda:calls.append(True))
    key=result["id"]
    assert calls==[True,True]
    assert result["state"]=="pending" and memory_count(root)==baseline
    assert context(evidence_fixture)["approved_advisory"]==[]
    store=LearningStore(root/"nexus.db")
    assert store.review(key,"approved","Reviewed test evidence")["state"]=="approved"
    assert memory_count(root)==baseline+1
    advisory=context(evidence_fixture)
    assert advisory["approved_advisory"]==[{"id":key,"evidence":evidence}]
    assert advisory["review_counts"]=={"pending":0,"approved":1,"rejected":0}
    assert advisory["authorization_to_execute"] is False
    repeated=record(evidence_fixture)
    assert repeated["id"]==key and repeated["created"] is False
    assert repeated["state"]=="approved" and memory_count(root)==baseline+1


@pytest.mark.parametrize("reader", ["context", "reuse"])
def test_approved_read_uses_one_snapshot(evidence_fixture, monkeypatch, reader):
    root, _, guardian, evidence = evidence_fixture
    key = record(evidence_fixture)["id"]
    path = root / "nexus.db"
    LearningStore(path).review(key, "approved", "Reviewed")
    with closing(sqlite3.connect(path)) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)

    verify = functional.verify_stored_functional

    def change_link_after_proposal(*args):
        # Commit synthetic corruption between the proposal and its linked observation.
        with closing(sqlite3.connect(path)) as writer, writer:
            writer.execute("UPDATE learning_proposals SET content='{}' WHERE id=?",
                           (evidence["observation_id"],))
        return verify(*args)

    def read():
        if reader == "context":
            return context(evidence_fixture)["approved_advisory"]
        return functional.select_reuse(
            root, guardian, ids=[key], model_identity=evidence["model_identity"],
            model_profile_sha256=evidence["model_profile_sha256"], paths=evidence["paths"]
        )["entries"]

    with monkeypatch.context() as patch:
        patch.setattr(functional, "verify_stored_functional", change_link_after_proposal)
        assert [item["id"] for item in read()] == [key]
    with pytest.raises(ValueError):
        read()


@pytest.mark.parametrize("reader", ["context", "reuse"])
def test_approved_read_rechecks_guardian_before_return(evidence_fixture, monkeypatch, reader):
    root, owner, guardian, evidence = evidence_fixture
    key = record(evidence_fixture)["id"]
    LearningStore(root / "nexus.db").review(key, "approved", "Reviewed")
    verify = functional.verify_stored_functional

    def revoke_after_verification(*args):
        result = verify(*args)
        owner.set_stopped(True)
        owner.set_stopped(False)
        return result

    monkeypatch.setattr(functional, "verify_stored_functional", revoke_after_verification)
    with pytest.raises(PermissionError, match="revoked"):
        if reader == "context":
            context(evidence_fixture)
        else:
            functional.select_reuse(
                root, guardian, ids=[key], model_identity=evidence["model_identity"],
                model_profile_sha256=evidence["model_profile_sha256"], paths=evidence["paths"]
            )


def test_refused_functional_record_writes_nothing(evidence_fixture):
    with pytest.raises(PermissionError):
        record(evidence_fixture,confirm=lambda *_:False)
    assert context(evidence_fixture)["review_counts"]=={"pending":0,"approved":0,"rejected":0}


@pytest.mark.parametrize("mode",["artifact","nested","caller"])
def test_functional_consent_rejects_mutated_evidence(evidence_fixture,mode):
    root,_,guardian,evidence=evidence_fixture
    def confirm(_,review):
        if mode=="artifact":
            review["artifact_sha256"]="0"*64
        elif mode=="nested":
            review["paths"].append("apps/desktop/src/profileSounds.ts")
        else:
            evidence["artifact_sha256"]="0"*64
        return True
    with pytest.raises(PermissionError,match="Evidence changed"):
        functional.publish_verified(root,guardian,evidence,confirm=confirm,recheck=lambda:None)
    assert evidence["paths"]==[PATH]
    assert context(evidence_fixture)["review_counts"]=={"pending":0,"approved":0,"rejected":0}
    assert memory_count(root)==0


@pytest.mark.parametrize("phase",[1,2])
def test_functional_consent_rejects_mutation_during_evidence_recheck(evidence_fixture,phase):
    root,_,guardian,evidence=evidence_fixture
    calls=[]
    def recheck():
        calls.append(True)
        if len(calls)==phase:
            evidence["artifact_sha256"]="0"*64
    with pytest.raises(PermissionError,match="Evidence changed"):
        functional.publish_verified(root,guardian,evidence,confirm=lambda *_:True,recheck=recheck)
    assert context(evidence_fixture)["review_counts"]["pending"]==0
    assert memory_count(root)==0


def test_recheck_failure_after_confirmation_blocks(evidence_fixture):
    calls=[]
    def recheck():
        calls.append(True)
        if len(calls)==2:
            raise PermissionError("Changed report")
    with pytest.raises(PermissionError):
        record(evidence_fixture,recheck=recheck)
    assert context(evidence_fixture)["approved_advisory"]==[]
    assert context(evidence_fixture)["review_counts"]["pending"]==0


def test_revocation_during_confirmation_blocks(evidence_fixture):
    _,owner,_,_=evidence_fixture
    def confirm(*_):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        record(evidence_fixture,confirm=confirm)
    assert context(evidence_fixture)["review_counts"]["pending"]==0


@pytest.mark.parametrize("changes",[
    {"causality_proven":True},{"integration_allowed":True},{"network_allowed":True},
    {"functional_validation":False},{"head_sha":"b"*40},
    {"validated_report_sha256":"e"*64},{"failed_check":"backend"},
    {"validated_unit":"nexus-validation-"+"1"*32+".service"},
    {"paths":["apps/backend/nexus/guardian.py"]},{"patch_sha256":"0"*64},
])
def test_invalid_or_unlinked_functional_evidence(evidence_fixture,changes):
    with pytest.raises(ValueError):
        record(evidence_fixture,changes=changes)
    assert context(evidence_fixture)["review_counts"]["pending"]==0


def test_generic_proposal_cannot_spoof_functional_provenance(evidence_fixture):
    root,_,_,_=evidence_fixture
    with pytest.raises(ValueError,match="Reserved"):
        LearningStore(root/"nexus.db").propose("experience","fake"," Developer-Functional:v1:fake",0.5)


def test_tampered_link_prevents_memory_approval(evidence_fixture):
    root,_,_,evidence=evidence_fixture
    key=record(evidence_fixture)["id"]
    with closing(sqlite3.connect(root/"nexus.db")) as db,db:
        db.execute("UPDATE learning_proposals SET content='{}' WHERE id=?",(evidence["observation_id"],))
    store=LearningStore(root/"nexus.db")
    with pytest.raises(ValueError):
        store.review(key,"approved","Tampered")
    assert store.get(key)["state"]=="pending" and memory_count(root)==0


def test_approved_functional_memory_remains_protected(evidence_fixture):
    from nexus.advanced_memory import AdvancedMemory
    root,owner,_,evidence=evidence_fixture
    key=record(evidence_fixture)["id"]
    store=LearningStore(root/"nexus.db")
    store.review(key,"approved","Reviewed")
    guardian=open_guardian(owner.path.parent,Policy(allowed=frozenset({
        "memory.read","memory.write","memory.delete"})))
    memory=AdvancedMemory(root/"nexus.db")
    before=memory.get(guardian,key)
    with pytest.raises(PermissionError,match="Protected memory"):
        memory.classify(guardian,key,"archived",False,None,before["revision"],True)
    with pytest.raises(PermissionError,match="Protected memory"):
        memory.delete(guardian,key,before["digest"],before["revision"],True)
    # The database boundary also rejects direct deletion.
    with pytest.raises(sqlite3.IntegrityError,match="protected memory"):
        with closing(sqlite3.connect(root/"nexus.db")) as db,db:
            db.execute("DELETE FROM memories WHERE id=?",(key,))
    assert memory.get(guardian,key)==before
    assert context(evidence_fixture)["approved_advisory"]==[{"id":key,"evidence":evidence}]
    assert context(evidence_fixture)["review_counts"]["approved"]==1
    assert memory_count(root)==1


def test_rejected_functional_experience_not_reused(evidence_fixture):
    root,_,_,_=evidence_fixture
    key=record(evidence_fixture)["id"]
    store=LearningStore(root/"nexus.db")
    store.review(key,"rejected","Not useful")
    assert context(evidence_fixture)["approved_advisory"]==[]
    assert context(evidence_fixture)["review_counts"]=={"pending":0,"approved":0,"rejected":1}
    assert memory_count(root)==0
    repeated=record(evidence_fixture)
    assert repeated["state"]=="rejected" and repeated["created"] is False
    assert context(evidence_fixture)["approved_advisory"]==[]


@pytest.fixture
def reuse_fixture(prepared,evidence_fixture):
    root,_,guardian,evidence=evidence_fixture
    key=record(evidence_fixture)["id"]
    LearningStore(root/"nexus.db").review(key,"approved","Review fixture")
    return root,guardian,prepared[3],prepared[4],evidence,key


def reuse_invoke(fixture,*,infer=None,confirm=lambda *_:True,ids=None,**overrides):
    import asyncio
    from test_developer_cognition import inference
    root,guardian,catalog,request,_,key=fixture
    args={**request,**overrides}
    args.pop("confirmed")
    return asyncio.run(learning.observe(root,guardian,catalog,**args,
        confirm=confirm,infer=infer or inference(),
        experience_ids=[key] if ids is None else ids))


def test_approved_experience_is_in_actual_prompt_and_receipt(reuse_fixture):
    import json
    from test_developer_cognition import inference
    root,guardian,_,_,evidence,key=reuse_fixture
    calls=[]
    confirmations=[]
    async def infer(*args,**kwargs):
        calls.append(args[3])
        return await inference()()
    result=reuse_invoke(reuse_fixture,infer=infer,
                       confirm=lambda title,doc:confirmations.append((title,doc)) or True)
    assert len(calls)==1
    payload=json.loads(calls[0].split("\n")[-1])
    context=confirmations[1][1]["context"]
    assert payload["approved_experience"]==cognition.experience_advisories(context)
    assert key not in calls[0] and context["entries"][0]["evidence_sha256"] not in calls[0]
    receipt=functional.reuse_receipt(context)
    assert receipt["ids"]==[key]
    assert context["entries"][0]["evidence_sha256"]==functional.row_for(evidence)[3]
    assert "Check the current defect independently" in context["entries"][0]["advisory"]
    assert result["proposal"]["experience_reuse"]==receipt
    assert result["observation"]["experience_reuse"]==receipt
    assert result["observation"]["prompt_sha256"]==cognition.patch.digest(calls[0].encode())
    assert confirmations[1][1]["context"]==context
    assert result["authorization_to_execute"] is False
    assert memory_count(root)==1
    item=LearningStore(root/"nexus.db").get(result["learning"]["id"])
    assert item["state"]=="pending"
    assert learning.verify_stored_observation(item["id"],item["kind"],item["content"],
        item["source"],item["confidence"])["experience_reuse"]==receipt
    assert not guardian.approvals


@pytest.mark.parametrize("mode",["declined","pending","rejected","wrong-id","duplicate","wrong-path","wrong-profile"])
def test_unapproved_or_mismatched_reuse_never_calls_model(reuse_fixture,evidence_fixture,mode):
    import asyncio
    from test_developer_cognition import OTHER
    root,guardian,catalog,request,evidence,key=reuse_fixture
    ids=[key]
    overrides={}
    if mode in {"pending","rejected"}:
        other=record(evidence_fixture,changes={"artifact_sha256":"4"*64})["id"]
        if mode=="rejected":
            LearningStore(root/"nexus.db").review(other,"rejected","Not useful")
        ids=[other]
    elif mode=="wrong-id":
        ids=["00000000-0000-0000-0000-000000000000"]
    elif mode=="duplicate":
        ids=[key,key]
    elif mode=="wrong-path":
        overrides["paths"]=[OTHER]
    elif mode=="wrong-profile":
        from test_developer_cognition import Catalog,IDENT
        class ChangedCatalog(Catalog):
            def list(self,g):
                return [{"identity":IDENT,"revision":1,"profile":{"tasks":["coding"],"quality":1}}]
        reuse_fixture=(root,guardian,ChangedCatalog(),request,evidence,key)
    async def denied(*args,**kwargs):
        pytest.fail("Unapproved experience reached model")
    with pytest.raises((ValueError,PermissionError)):
        reuse_invoke(reuse_fixture,ids=ids,infer=denied,
            confirm=lambda title,doc:not(mode=="declined" and "contexto" in title),**overrides)


def test_experience_revalidated_after_inference(reuse_fixture):
    from test_developer_cognition import inference
    root,_,_,_,_,key=reuse_fixture
    async def changed(*args,**kwargs):
        # Review state corruption is a synthetic integrity test, not a public operation.
        with closing(sqlite3.connect(root/"nexus.db")) as db,db:
            db.execute("UPDATE learning_proposals SET state='rejected' WHERE id=?",(key,))
        return await inference()()
    with pytest.raises(PermissionError,match="not approved"):
        reuse_invoke(reuse_fixture,infer=changed)


def test_rejected_model_output_retains_context_provenance(reuse_fixture):
    from test_developer_cognition import inference
    result=reuse_invoke(reuse_fixture,infer=inference("NO_PATCH"))
    assert result["proposal"] is None
    assert result["observation"]["outcome"]=="exact_validation_rejected"
    assert result["observation"]["experience_reuse"]["ids"]==[reuse_fixture[-1]]
    assert result["learning"]["state"]=="pending"
    assert result["observation"]["functional_validation"] is False


def test_reuse_requires_memory_read_permission(prepared,reuse_fixture):
    root,owner,_,catalog,request=prepared
    guardian=open_guardian(owner.path.parent,Policy(allowed=frozenset({
        "developer.read","learning.read","learning.write",*cognition.PERMISSIONS}),
        approval_required=frozenset({learning.ACTION})))
    async def denied(*args,**kwargs):
        pytest.fail("Unauthorized memory access reached model")
    fixture=(root,guardian,catalog,request,reuse_fixture[-2],reuse_fixture[-1])
    with pytest.raises(PermissionError):
        reuse_invoke(fixture,infer=denied)


def test_default_inference_does_not_include_approved_experience(reuse_fixture):
    import asyncio
    import json
    from test_developer_cognition import inference
    root,guardian,catalog,request,_,_=reuse_fixture
    calls=[]
    async def infer(*args,**kwargs):
        calls.append(args[3])
        return await inference()()
    result=asyncio.run(cognition.propose(root,guardian,catalog,**request,infer=infer))
    assert "approved_experience" not in json.loads(calls[0].split("\n")[-1])
    assert "experience_reuse" not in result


def test_reuse_context_over_budget_never_truncates():
    request={"paths":[PATH],"goal":"Fix"}
    source={PATH:b"x"*64+b"\n"}
    ordinary=cognition.prompt_for(request,source,4096,512)
    bound=len(ordinary.encode())+512+256
    assert cognition.prompt_for(request,source,bound,512)==ordinary
    with pytest.raises(ValueError,match="context budget"):
        cognition.prompt_for(request,source,bound,512,experience_context={"entries":[{"advisory":"Review current source independently."}]})


@pytest.mark.parametrize("receipt",[
    {"ids":[],"context_sha256":"a"*64},
    {"ids":["not-a-uuid"],"context_sha256":"a"*64},
    {"ids":["00000000-0000-0000-0000-000000000000"],"context_sha256":"bad"},
    {"ids":["00000000-0000-0000-0000-000000000000"],"context_sha256":"a"*64,"extra":True},
])
def test_invalid_reuse_receipt_is_rejected(receipt):
    with pytest.raises(ValueError):
        functional.validate_reuse_receipt(receipt)


def test_model_prompt_does_not_depend_on_experience_record_identity():
    request={"paths":[PATH],"goal":"Fix"}
    source={PATH:b"old\n"}
    first={"entries":[{"id":"one","evidence_sha256":"a"*64,"advisory":"Check current source."}]}
    second={"entries":[{"id":"two","evidence_sha256":"b"*64,"advisory":"Check current source."}]}
    assert cognition.prompt_for(request,source,4096,512,experience_context=first)==cognition.prompt_for(
        request,source,4096,512,experience_context=second)
    assert functional.reuse_receipt(first)!=functional.reuse_receipt(second)


def test_indexed_reuse_observation_carries_original_output_and_context(reuse_fixture):
    import json
    from test_developer_cognition import inference,indexed_edit
    calls=[]
    async def infer(*args,**kwargs):
        calls.append((args[3],kwargs))
        return await inference(indexed_edit(line=1,new="new"))()
    result=reuse_invoke(reuse_fixture,infer=infer,indexed=True)
    assert len(calls)==1
    assert calls[0][1]["response_contract"]=="developer-lines-v1"
    assert json.loads(calls[0][0].split("\n")[-1])["files"][PATH]=="1: old"
    assert result["observation"]["output_format"]=="indexed-line-v1"
    assert result["observation"]["model_output_sha256"]==cognition.patch.digest(
        indexed_edit(line=1,new="new").encode())
    assert result["proposal"]["experience_reuse"]==result["observation"]["experience_reuse"]
    assert result["proposal"]["tests_executed"] is False


def test_indexed_edit_requires_selected_experience(prepared):
    import asyncio
    root,_,guardian,catalog,request=prepared
    async def denied(*args,**kwargs):
        pytest.fail("Indexed edit without experience reached model")
    with pytest.raises(ValueError,match="explicit experience"):
        asyncio.run(cognition.propose(root,guardian,catalog,**request,indexed=True,infer=denied))


def test_targeted_reuse_binds_exact_target_and_observation(reuse_fixture):
    import json
    from test_developer_cognition import inference,target_response
    root,guardian,catalog,request,_,key=reuse_fixture
    calls=[]
    confirmations=[]
    async def infer(*args,**kwargs):
        calls.append((args[3],kwargs))
        return await inference(target_response("new"))()
    result=reuse_invoke(reuse_fixture,infer=infer,target_line=1,
        confirm=lambda title,doc:confirmations.append((title,doc)) or True)
    target=cognition.reviewed_target({PATH:b"old\n"},[PATH],1)
    target_sha=cognition.patch.digest(cognition.canonical(target))
    assert len(calls)==1 and calls[0][1]["response_contract"]=="developer-target-line-v1"
    assert json.loads(calls[0][0].split("\n")[-1])["target"]=="old"
    assert confirmations[1][1]["target"]==target
    assert confirmations[1][1]["target_sha256"]==target_sha
    assert result["proposal"]["target_sha256"]==result["observation"]["target_sha256"]==target_sha
    assert result["observation"]["output_format"]=="target-line-v1"
    assert result["proposal"]["experience_reuse"]==result["observation"]["experience_reuse"]
    assert result["proposal"]["authorization_to_execute"] is False


@pytest.mark.parametrize("mode",["without-experience","conflicting-contract","wrong-target"])
def test_targeted_reuse_rejects_unapproved_or_invalid_target(prepared,reuse_fixture,mode):
    import asyncio
    root,guardian,catalog,request,_,key=reuse_fixture
    async def denied(*args,**kwargs):
        pytest.fail("Invalid target reached model")
    if mode=="without-experience":
        with pytest.raises(ValueError,match="explicit experience"):
            asyncio.run(cognition.propose(root,guardian,catalog,**request,target_line=1,infer=denied))
    else:
        with pytest.raises(ValueError):
            reuse_invoke(reuse_fixture,infer=denied,target_line=2 if mode=="wrong-target" else 1,
                         indexed=mode=="conflicting-contract")


def test_targeted_rejection_keeps_target_provenance(reuse_fixture):
    from test_developer_cognition import inference,target_response
    result=reuse_invoke(reuse_fixture,infer=inference(target_response("old")),target_line=1)
    assert result["proposal"] is None
    assert result["observation"]["rejection_reason"]=="indexed_line_unchanged"
    assert result["observation"]["target_sha256"]==cognition.patch.digest(cognition.canonical(
        cognition.reviewed_target({PATH:b"old\n"},[PATH],1)))
    assert result["learning"]["state"]=="pending"


@pytest.mark.parametrize("replacement", ["deny", "allow", "write-deny"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_functional_record_requires_scoped_policy_and_write(evidence_fixture, monkeypatch, replacement, phase):
    root, _, guardian, _ = evidence_fixture
    baseline = memory_count(root)
    def revoke():
        allowed = {"developer.read", "learning.read", "learning.write", "memory.read", *cognition.PERMISSIONS}
        required = {learning.ACTION, functional.ACTION}
        if replacement == "write-deny":
            allowed.remove("learning.write")
        else:
            required.remove(functional.ACTION)
            if replacement == "allow":
                allowed.add(functional.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed), approval_required=frozenset(required))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == functional.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda *a: pytest.fail("Confirmation after policy revocation")) if phase == "entry" else (lambda *a: True)
    with pytest.raises(PermissionError):
        record(evidence_fixture, confirm=confirm)
    assert context(evidence_fixture)["review_counts"] == {"pending": 0, "approved": 0, "rejected": 0}
    assert memory_count(root) == baseline
