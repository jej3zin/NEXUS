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


def test_refused_functional_record_writes_nothing(evidence_fixture):
    with pytest.raises(PermissionError):
        record(evidence_fixture,confirm=lambda *_:False)
    assert context(evidence_fixture)["review_counts"]=={"pending":0,"approved":0,"rejected":0}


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
