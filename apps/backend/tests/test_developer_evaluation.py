"""Controlled paired evaluation; fake inference never counts as live evidence."""
import asyncio
import json
from contextlib import closing
import sqlite3

import pytest

from nexus import developer_evaluation as evaluation
from nexus import developer_cognition as cognition
from nexus.learning import LearningStore
from test_developer_access import profile
from test_developer_cognition import prepared, IDENT, inference
from test_developer_functional_learning import evidence_fixture, record

REFERENCE=b'function setReaction() {\n    if (reaction === undefined) delete next[side];\n    else next[side] = reaction;\n}\n'


@pytest.fixture
def evaluation_fixture(prepared,evidence_fixture):
    root,owner,guardian,evidence=evidence_fixture
    # The unit fixture is synthetic; the native test uses actual full-stack evidence.
    key=record(evidence_fixture,changes={"paths":[evaluation.PATH]})["id"]
    LearningStore(root/"nexus.db").review(key,"approved","Synthetic test evidence")
    return root,owner,guardian,prepared[3],key


def test_suite_has_four_distinct_single_line_variants():
    suite=evaluation.cases(REFERENCE)
    assert len(suite)==4 and len({source for _,source,_ in suite})==4
    for _,source,line in suite:
        assert line==2
        assert source.splitlines()[0]==REFERENCE.splitlines()[0]
        assert source.splitlines()[2:]==REFERENCE.splitlines()[2:]
        assert source!=REFERENCE


@pytest.mark.parametrize("source",[b"missing\n",REFERENCE+REFERENCE])
def test_suite_rejects_missing_or_ambiguous_reference(source):
    with pytest.raises(ValueError,match="missing or ambiguous"):
        evaluation.cases(source)


@pytest.mark.parametrize("body,outcome",[
    (evaluation.REFERENCE,"exact_correct"),
    ("if (reaction === undefined) delete next.user;","semantic_mismatch"),
    (" invalid","exact_rejected"),
])
def test_score_distinguishes_structure_and_semantics(body,outcome):
    _,source,line=evaluation.cases(REFERENCE)[0]
    result=evaluation.score(json.dumps({"new":body}),source,line,REFERENCE,lambda:None)
    assert result["outcome"]==outcome
    assert result["output_bytes"]>0
    assert (result["patch_sha256"] is None)==(outcome=="exact_rejected")


def test_resource_samples_are_numeric_and_never_peak():
    raw={"system_resources":{"ram_before":{"total":100,"available":50},
         "ram_after":{"total":100,"available":False},
         "gpu_before":[{"total_mib":4096,"used_mib":100,"name":"not retained"}],
         "gpu_after":[],"peak_measured":True}}
    sampled=evaluation.resource_samples(raw)
    assert sampled["ram_before"]=={"total_bytes":100,"available_bytes":50}
    assert sampled["ram_after"] is None
    assert sampled["gpu_before"]=={"total_mib":4096,"used_mib":100}
    assert sampled["gpu_after"] is None
    assert sampled["peak_measured"] is False and sampled["host_wide"] is True


def test_summarize_rejects_partial_pairs():
    with pytest.raises(ValueError,match="Incomplete"):
        evaluation.summarize([])


@pytest.mark.parametrize("mode",["positive","tie","negative"])
def test_paired_evaluation_is_controlled_and_reports_all_outcomes(evaluation_fixture,mode):
    root,_,guardian,catalog,key=evaluation_fixture
    calls=[]
    events={}
    approvals=[]
    def confirm(doc):
        approvals.append(doc)
        return True
    def emit(name,record):
        assert name not in events
        events[name]=record
    async def infer(*args,**kwargs):
        payload=json.loads(args[3].split("\n")[-1])
        calls.append((payload,kwargs))
        with_exp="approved_experience" in payload
        correct=mode=="tie" or (mode=="positive" and with_exp) or (mode=="negative" and not with_exp)
        # Exact structural edit but intentionally wrong on losing arm.
        body=evaluation.REFERENCE if correct else "return history;"
        return await inference(json.dumps({"new":body}),elapsed_ms=10+len(calls))()
    report=asyncio.run(evaluation.evaluate(root,guardian,catalog,reviewed=REFERENCE,
        trusted_sha="a"*40,model_identity=IDENT,experience_ids=[key],
        confirm=confirm,emit=emit,infer=infer))
    assert len(calls)==8 and len(approvals)==9 and len(events)==10
    assert list(events)[0]=="evaluation-plan.json" and list(events)[-1]=="evaluation-result.json"
    assert report["summary"]["observed_direction"]==mode
    assert report["summary"]["accuracy_delta_percentage_points"]=={"positive":100,"tie":0,"negative":-100}[mode]
    assert report["summary"]["causality_proven"] is False
    assert report["summary"]["automatic_promotion"] is False
    assert report["memory_written"] is False
    for i in range(0,8,2):
        first,second=calls[i][0],calls[i+1][0]
        assert ("approved_experience" in first)==(i%4==2)
        assert {k:v for k,v in first.items() if k!="approved_experience"}=={
            k:v for k,v in second.items() if k!="approved_experience"}
    for _,kwargs in calls:
        assert kwargs=={"pinned":IDENT,"response_contract":"developer-target-line-v1"}
    assert report["plan_sha256"]==cognition.patch.digest(cognition.canonical(events["evaluation-plan.json"])+b"\n")
    assert all(row["plan_sha256"]==report["plan_sha256"] for row in report["trials"])
    from copy import deepcopy
    plan=events["evaluation-plan.json"]
    rows=[events[f"evaluation-trial-{i}.json"] for i in range(1,9)]
    assert evaluation.verify_completed(plan,rows,report)
    bad=deepcopy(report)
    bad["summary"]["causality_proven"]=True
    with pytest.raises(ValueError,match="chain differs"):
        evaluation.verify_completed(plan,rows,bad)
    altered=deepcopy(rows)
    altered[0]["prompt_sha256"]="0"*64
    bad=deepcopy(report)
    bad["trials"]=altered
    with pytest.raises(ValueError,match="trial differs"):
        evaluation.verify_completed(plan,altered,bad)

    assert not guardian.approvals
    with closing(sqlite3.connect(root/"nexus.db")) as db:
        assert db.execute("SELECT count(*) FROM memories").fetchone()[0]==1
        assert db.execute("SELECT count(*) FROM learning_proposals").fetchone()[0]==2


@pytest.mark.parametrize("mode",["declined","trial-declined","revoked","profile-changed","provider-error","identity-changed"])
def test_interrupted_evaluation_never_publishes_complete_score(evaluation_fixture,mode):
    root,owner,guardian,catalog,key=evaluation_fixture
    events={}
    calls=[]
    def confirm(doc):
        if mode=="declined":
            return False
        if mode=="trial-declined" and doc["operation"]=="evaluate-one-local-inference":
            return False
        if mode=="revoked" and doc["operation"]=="evaluate-one-local-inference":
            owner.set_stopped(True)
            owner.set_stopped(False)
        if mode=="profile-changed" and doc["operation"]=="evaluate-one-local-inference":
            catalog.revision+=1
        return True
    async def infer(*args,**kwargs):
        calls.append(True)
        if mode=="provider-error":
            raise RuntimeError("Provider unavailable")
        return {"identity":"wrong","provider":"ollama","elapsed_ms":1,"text":"{}"}
    with pytest.raises((PermissionError,RuntimeError)):
        asyncio.run(evaluation.evaluate(root,guardian,catalog,reviewed=REFERENCE,
            trusted_sha="a"*40,model_identity=IDENT,experience_ids=[key],
            confirm=confirm,emit=lambda n,r:events.update({n:r}),infer=infer))
    assert len(calls)==int(mode in {"provider-error","identity-changed"})
    assert "evaluation-result.json" not in events
    assert "evaluation-trial-1.json" not in events
