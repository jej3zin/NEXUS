"""Read-only historical evidence audit regression."""
import importlib.util
from pathlib import Path
from copy import deepcopy
import subprocess
import sys

import pytest

# Local CI is also collected independently from apps/backend. In that
# invocation pytest selects the repository root and the backend project
# is not installed as a package. Bind imports to this test's checkout,
# not the working directory, ambient PYTHONPATH or another test suite.
BACKEND=Path(__file__).resolve().parents[2]/"apps"/"backend"
sys.path.insert(0,str(BACKEND))
from nexus import developer_evaluation as evaluation
from nexus import developer_cognition as cognition
from nexus.developer_functional_learning import REACTION_ADVISORY

spec=importlib.util.spec_from_file_location("cognitive_audit",Path(__file__).with_name("audit-cognitive-cycle.py"))
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
cycle=audit.cycle
REFERENCE=b'function setReaction() {\n    if (reaction === undefined) delete next[side];\n    else next[side] = reaction;\n}\n'
TRUSTED="a"*40
RECEIPT={"ids":["00000000-0000-0000-0000-000000000001"],"context_sha256":"b"*64}


def evidence(tmp_path,mode):
    tmp_path.chmod(0o700)
    trials=[]
    advisory={"entries":[{"advisory":REACTION_ADVISORY}]}
    for i,(label,source,line) in enumerate(evaluation.cases(REFERENCE)):
        target=cognition.reviewed_target({evaluation.PATH:source},[evaluation.PATH],line)
        for arm in (evaluation.ARMS if i%2==0 else evaluation.ARMS[::-1]):
            prompt=cognition.prompt_for({"paths":[evaluation.PATH],"goal":evaluation.GOAL},
                {evaluation.PATH:source},4096,512,target_line=line,
                experience_context=advisory if arm==evaluation.ARMS[1] else None)
            trials.append({"case":label,"arm":arm,"target":target,
                "prompt_sha256":cycle.digest(prompt.encode()),"prompt_bytes":len(prompt.encode())})
    if mode=="wrong-prompt":
        trials[0]["prompt_sha256"]="0"*64
    if mode=="wrong-order":
        trials[0],trials[1]=trials[1],trials[0]
    plan={"version":1,"trusted_sha":TRUSTED,"reference_sha256":cycle.digest(REFERENCE),
          "contract":"developer-target-line-v1","suite":"reaction-removal-targeted-v1",
          "target_provided":True,"network_allowed":False,"integration_allowed":False,
          "context_tokens":4096,"output_tokens":512,"experience_reuse":RECEIPT,
          "model_identity":"local@"+"c"*64,"trials":trials}
    if mode=="wrong-reference":
        plan["reference_sha256"]="0"*64
    plan_sha=cycle.publish(tmp_path,"evaluation-plan.json",plan)
    rows=[{**trial,"trial":i,"plan_sha256":plan_sha,"outcome":"exact_correct",
           "elapsed_ms":10,"output_bytes":56,"integration_allowed":False}
          for i,trial in enumerate(trials,1)]
    report={**{k:plan[k] for k in ("suite","trusted_sha","model_identity","experience_reuse")},
            "plan_sha256":plan_sha,"trials":rows,"summary":evaluation.summarize(rows),
            "target_provided":True,"integration_allowed":False,"network_allowed":False,"memory_written":False}
    if mode=="false-promotion":
        report["summary"]["automatic_promotion"]=True
    report_sha=cycle.publish(tmp_path,"evaluation-result.json",report)
    for i,row in enumerate(rows,1):
        if i==1 and mode=="missing":
            continue
        row=deepcopy(row)
        if i==1 and mode=="tampered-trial":
            row["elapsed_ms"]=100
        cycle.publish(tmp_path,f"evaluation-trial-{i}.json",row)
    return plan_sha,report_sha


def invoke(tmp_path,mode):
    plan,report=evidence(tmp_path,mode)
    return audit.evaluation_chain(tmp_path,expected_plan="0"*64 if mode=="wrong-plan-hash" else plan,
        expected_report="0"*64 if mode=="wrong-report-hash" else report,
        trusted=TRUSTED,reference=REFERENCE,reuse={"experience_reuse":
            {**RECEIPT,"context_sha256":"0"*64} if mode=="wrong-receipt" else RECEIPT})


def test_historical_evaluation_reconstructs_all_eight_prompts(tmp_path):
    result=invoke(tmp_path,"valid")
    assert result["summary"]["paired_ties"]==4
    assert result["summary"]["automatic_promotion"] is False
    assert len(result["trials"])==8


@pytest.mark.parametrize("mode",["wrong-prompt","wrong-order","wrong-reference","false-promotion",
    "missing","tampered-trial","wrong-plan-hash","wrong-report-hash","wrong-receipt"])
def test_historical_evaluation_refuses_inconsistent_or_unanchored_records(tmp_path,mode):
    with pytest.raises((ValueError,PermissionError,FileNotFoundError)):
        invoke(tmp_path,mode)


def test_anchored_evidence_rejects_symlink(tmp_path):
    tmp_path.chmod(0o700)
    sha=cycle.publish(tmp_path,"source.json",{"test":True})
    (tmp_path/"link.json").symlink_to(tmp_path/"source.json")
    with pytest.raises(OSError):
        audit.anchored(tmp_path/"link.json",sha)


@pytest.mark.parametrize("mode",["valid","wrong-parent","wrong-seed","wrong-tree"])
def test_restoration_checks_real_git_objects(tmp_path,mode):
    tmp_path.chmod(0o700)
    bridge=cycle.load("cognitive-cycle")
    original=tmp_path/"original"
    original.mkdir(mode=0o700)
    bridge.git(original,"init","--quiet","--object-format=sha1","--template=")
    path=original/bridge.FIXTURE_PATH
    path.parent.mkdir(parents=True)
    path.write_bytes(REFERENCE)
    bridge.git(original,"add","--",bridge.FIXTURE_PATH)
    bridge.git(original,"commit","--quiet","-m","reference")
    trusted=bridge.oid(bridge.git(original,"rev-parse","HEAD"))
    repo=bridge.initialize_repo(original,tmp_path/"candidate.git",trusted)
    defective=REFERENCE.replace(bridge.FIXTURE_OLD,bridge.FIXTURE_BAD)
    actual=defective if mode!="wrong-seed" else REFERENCE.replace(bridge.FIXTURE_OLD,b"return value;")
    base=bridge.commit_changes(repo,trusted,{bridge.FIXTURE_PATH:REFERENCE},
        {bridge.FIXTURE_PATH:actual},lambda:None,ref="seed",message="seed")
    head=bridge.commit_changes(repo,base,{bridge.FIXTURE_PATH:actual},
        {bridge.FIXTURE_PATH:REFERENCE if mode!="wrong-tree" else b"return other;\n"},
        lambda:None,ref="candidate",message="candidate")
    if mode=="valid":
        audit.restoration(repo,trusted,base,head,defective,REFERENCE)
    else:
        with pytest.raises(PermissionError):
            audit.restoration(repo,trusted,head if mode=="wrong-parent" else base,
                              base if mode=="wrong-parent" else head,defective,REFERENCE)


def test_audit_collection_imports_backend_without_ambient_pythonpath(tmp_path):
    """Fresh isolated interpreter, outside the checkout, with no earlier imports."""
    script=Path(__file__).resolve()
    result=subprocess.run(
        [sys.executable,"-I","-B","-c",
         "import runpy, sys; runpy.run_path(sys.argv[1])",str(script)],
        cwd=tmp_path,capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stdout+result.stderr
