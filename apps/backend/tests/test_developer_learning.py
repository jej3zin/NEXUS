"""Managed observation persistence, idempotency and human memory review."""
import asyncio
from contextlib import closing
import sqlite3

import pytest

from nexus import developer_learning as learning
from nexus import developer_cognition as cognition
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.learning import LearningStore
from nexus.agent_controls import AgentControls
from test_developer_cognition import prepared, inference, replacement, PATH
from test_developer_access import profile


@pytest.fixture
def observed(prepared):
    root,owner,_,catalog,request=prepared
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.read","learning.read","learning.write",*cognition.PERMISSIONS}),
        approval_required=frozenset({learning.ACTION})))
    return root,owner,guardian,catalog,request


def invoke(observed,*,infer=None,confirm=lambda *_:True,**overrides):
    root,_,guardian,catalog,request=observed
    args={**request,**overrides}
    args.pop("confirmed")
    return asyncio.run(learning.observe(root,guardian,catalog,**args,
        confirm=confirm,infer=infer or inference(replacement())))


def memory_count(root):
    with closing(sqlite3.connect(root/"nexus.db")) as db:
        return db.execute("SELECT count(*) FROM memories").fetchone()[0]


def test_pending_observation_survives_reopen_and_review(observed):
    root,_,guardian,_,_=observed
    baseline=memory_count(root)
    result=invoke(observed)
    obs=result["observation"]
    key=result["learning"]["id"]
    assert obs["outcome"]=="patch_verified" and obs["functional_validation"] is False
    assert result["proposal"]["patch_sha256"]==obs["patch_sha256"]
    assert result["learning"]["created"] is True
    assert result["authorization_to_execute"] is False
    assert memory_count(root)==baseline
    store=LearningStore(root/"nexus.db")
    item=store.get(key)
    assert item["state"]=="pending"
    assert "Correct the reviewed fixture" not in item["content"]
    assert "return " not in item["content"] and '"patch":' not in item["content"]
    assert store.review(key,"approved","Human reviewed exact evidence")["state"]=="approved"
    assert memory_count(root)==baseline+1
    summary=learning.summarize(root,guardian)
    assert summary["distinct_evidence"]==1
    assert summary["groups"][0]["approved"]==1
    assert summary["groups"][0]["patch_verified"]==1
    assert summary["functional_validation"] is False
    assert summary["automatic_ranking"] is False


def test_same_evidence_deduplicated_without_resetting_review(observed):
    root,_,guardian,_,_=observed
    first=invoke(observed)
    key=first["learning"]["id"]
    LearningStore(root/"nexus.db").review(key,"rejected","Not useful")
    second=invoke(observed)
    assert second["learning"]["id"]==key
    assert second["learning"]["state"]=="rejected"
    assert second["learning"]["created"] is False
    assert learning.summarize(root,guardian)["distinct_evidence"]==1
    assert memory_count(root)==0


def test_rejected_output_is_not_a_success_or_functional_claim(observed):
    root,_,guardian,_,_=observed
    text='{"edits":[{"path":"'+PATH+'","old":"old"}]}'
    result=invoke(observed,infer=inference(text))
    assert result["proposal"] is None
    assert result["observation"]["outcome"]=="exact_validation_rejected"
    assert result["observation"]["functional_validation"] is False
    assert result["observation"]["model_output_sha256"]==cognition.patch.digest(text.encode())
    assert text not in LearningStore(root/"nexus.db").get(result["learning"]["id"])["content"]
    assert learning.summarize(root,guardian)["groups"][0]["exact_validation_rejected"]==1
    assert memory_count(root)==0


@pytest.mark.parametrize("field,value",[
    ("functional_validation", True), ("model_output_sha256", "0"*64),
])
def test_observation_consent_rejects_mutated_evidence(observed,field,value):
    root,_,guardian,_,_=observed
    def confirm(title,review):
        if title.startswith("Registrar observação"):
            review[field]=value
        return True
    with pytest.raises(PermissionError,match="Evidence changed"):
        invoke(observed,confirm=confirm)
    assert learning.summarize(root,guardian)["distinct_evidence"]==0
    assert memory_count(root)==0


def test_declined_inference_does_not_call_model_or_write(observed):
    root,_,guardian,_,_=observed
    async def denied(*args,**kwargs):
        pytest.fail("No inference permitted")
    with pytest.raises(PermissionError):
        invoke(observed,infer=denied,confirm=lambda *_:False)
    assert learning.summarize(root,guardian)["distinct_evidence"]==0


def test_declined_persistence_does_not_write(observed):
    root,_,guardian,_,_=observed
    approvals=iter([True,False])
    with pytest.raises(PermissionError):
        invoke(observed,confirm=lambda *_:next(approvals))
    assert learning.summarize(root,guardian)["distinct_evidence"]==0
    assert memory_count(root)==0


@pytest.mark.parametrize("change",["stop-resume","agent-disable-enable"])
def test_revocation_during_record_confirmation_denies_write(observed,change):
    root,owner,guardian,_,_=observed
    calls=[]
    def confirm(*_):
        calls.append(True)
        if len(calls)==2:
            if change=="stop-resume":
                owner.set_stopped(True)
                owner.set_stopped(False)
            else:
                controls=AgentControls(root/"nexus.db")
                controls.set("agent","developer",False)
                controls.set("agent","developer",True)
        return True
    with pytest.raises(PermissionError):
        invoke(observed,confirm=confirm)
    assert learning.summarize(root,guardian)["distinct_evidence"]==0


def test_infrastructure_failure_is_not_model_observation(observed):
    root,_,guardian,_,_=observed
    async def unavailable(*args,**kwargs):
        raise RuntimeError("Provider unavailable")
    with pytest.raises(RuntimeError):
        invoke(observed,infer=unavailable)
    assert learning.summarize(root,guardian)["distinct_evidence"]==0


def test_tampered_observation_fails_closed(observed):
    root,_,guardian,_,_=observed
    key=invoke(observed)["learning"]["id"]
    with closing(sqlite3.connect(root/"nexus.db")) as db,db:
        db.execute("UPDATE learning_proposals SET content=? WHERE id=?",("{}",key))
    with pytest.raises(ValueError):
        learning.summarize(root,guardian)
    store=LearningStore(root/"nexus.db")
    with pytest.raises(ValueError):
        store.review(key,"approved","Tampered evidence")
    assert store.get(key)["state"]=="pending" and memory_count(root)==0
    with pytest.raises(PermissionError):
        invoke(observed)


@pytest.mark.parametrize("source",["developer-observation:v1:"+"a"*64,
                                  " Developer-Observation:v1:fake"])
def test_generic_learning_cannot_spoof_reserved_source(observed,source):
    root,_,_,_,_=observed
    with pytest.raises(ValueError,match="Reserved"):
        LearningStore(root/"nexus.db").propose("experience","fake",source,0.5)


def test_learning_permission_required_before_inference(observed):
    root,owner,_,catalog,request=observed
    guardian=open_guardian(owner.path.parent,Policy(
        allowed=frozenset({"developer.read",*cognition.PERMISSIONS}),
        approval_required=frozenset({learning.ACTION})))
    async def denied(*args,**kwargs):
        pytest.fail("No learning permission")
    with pytest.raises(PermissionError):
        invoke((root,owner,guardian,catalog,request),infer=denied)


def test_private_mode_denied(observed,monkeypatch):
    monkeypatch.setenv("NEXUS_SESSION_MODE","private")
    with pytest.raises(PermissionError):
        invoke(observed)


@pytest.mark.parametrize("replacement", ["deny", "allow", "write-deny"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_observation_requires_scoped_policy_and_write(observed, monkeypatch, replacement, phase):
    root, _, guardian, _, _ = observed
    def revoke():
        allowed = {"developer.read", "learning.read", "learning.write", *cognition.PERMISSIONS}
        required = {learning.ACTION}
        if replacement == "write-deny":
            allowed.remove("learning.write")
        else:
            required.clear()
            if replacement == "allow":
                allowed.add(learning.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed), approval_required=frozenset(required))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == learning.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda *a: pytest.fail("Confirmation after policy revocation")) if phase == "entry" else (lambda *a: True)
    with pytest.raises(PermissionError):
        invoke(observed, confirm=confirm)
    assert learning.summarize(root, guardian)["distinct_evidence"] == 0
    assert memory_count(root) == 0


def test_revoked_learning_write_during_inference_discards_observation(observed):
    root, _, guardian, _, _ = observed
    async def changed(*args, **kwargs):
        guardian.policy = Policy(allowed=frozenset({"developer.read", "learning.read", *cognition.PERMISSIONS}),
            approval_required=frozenset({learning.ACTION}))
        return await inference(replacement())()
    calls = []
    with pytest.raises(PermissionError):
        invoke(observed, infer=changed, confirm=lambda *a: calls.append(a) or True)
    assert len(calls) == 1
    assert learning.summarize(root, guardian)["distinct_evidence"] == 0
    assert memory_count(root) == 0
