"""Regression for trusted full-stack cycle orchestration, not a real full-stack run."""
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

spec=importlib.util.spec_from_file_location("development_cycle",Path(__file__).with_name("development-cycle.py"))
cycle=importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)
BASE="a"*40
FIRST="b"*40
SECOND="c"*40
THIRD="d"*40
TRUSTED="e"*40
HASH="f"*64
UNIT="nexus-validation-"+"1"*32+".service"
CHECKS=[{"name":"backend","argv":["pytest"]},{"name":"frontend","argv":["npm","test"]},
        {"name":"rust","argv":["cargo","test"]},{"name":"native_smoke","argv":["smoke"]}]


def report():
    return {"base_sha":BASE,"head_sha":SECOND,"service_unit":UNIT,"executor_sha256":HASH,
            "integration_allowed":False,"state":"checks_completed","preflight":{"ready":True},
            "results":[{**row,"exit_code":0} for row in CHECKS],
            "artifact":{"format":"nexus-local-release-v1","packaged_health":True,
                        "name":SECOND+"-"+"2"*32,"sha256":HASH}}


def classify(doc,code=0,verify=lambda artifact:None):
    return cycle.classify(doc,base=BASE,head=SECOND,unit=UNIT,executor_sha=HASH,
                          checks=CHECKS,exit_code=code,verify_artifact=verify)


def test_exact_complete_report_and_artifact():
    seen=[]
    result=classify(report(),verify=seen.append)
    assert result["state"]=="validated" and len(seen)==1
    assert seen[0]==report()["artifact"]


@pytest.mark.parametrize("key,value",[("head_sha",FIRST),("service_unit","other.service"),
                                     ("executor_sha256","0"*64),("integration_allowed",True),
                                     ("results",[]),("artifact",None),("preflight",{"ready":False})])
def test_invalid_success_never_validates(key,value):
    with pytest.raises(ValueError):
        classify({**report(),key:value},verify=lambda *a:pytest.fail("invalid success"))


def test_wrong_order_and_bool_exit_code_rejected():
    doc=report()
    doc["results"].reverse()
    with pytest.raises(ValueError):
        classify(doc)
    doc=report()
    doc["results"][0]["exit_code"]=False
    with pytest.raises(ValueError):
        classify(doc)


def test_artifact_tampering_blocks():
    def tampered(*args):
        raise PermissionError("Digest mismatch")
    with pytest.raises(PermissionError):
        classify(report(),verify=tampered)


def test_classification_separates_failed_checks_and_environment():
    doc=report()
    doc.update(state="blocked",artifact=None,results=[{**CHECKS[0],"exit_code":1}])
    assert classify(doc,1)["state"]=="check_failed"
    doc.update(preflight={"ready":False},results=[])
    assert classify(doc,1)["state"]=="environment_or_export_blocked"
    doc=report()
    doc.update(state="blocked",artifact=None,export_error="PermissionError")
    assert classify(doc,1)["state"]=="environment_or_export_blocked"


def run(tmp_path,heads,execute,confirm=lambda *a:True,check=lambda:None):
    tmp_path.chmod(0o700)
    return cycle.run_cycle(tmp_path,BASE,heads,trusted_sha=TRUSTED,manifest_sha=HASH,
                           execute=execute,confirm=confirm,check=check)


def outcome(head,state):
    result={"head_sha":head,"state":state,"failed_check":"backend" if state=="check_failed" else None,
            "report_sha256":cycle.digest(head.encode()),"artifact":None,
            "service_unit":"nexus-validation-"+head[:32]+".service"}
    if state=="check_failed":
        result["exit_code"]=1
    elif state=="validated":
        result["artifact"]={"format":"nexus-local-release-v1","name":head+"-"+"2"*32,
                            "sha256":HASH,"packaged_health":True}
    return result


def test_failure_then_corrected_candidate_generates_pending_lesson(tmp_path):
    called=[]
    def execute(head):
        called.append(head)
        return outcome(head,"check_failed" if head==FIRST else "validated")
    result=run(tmp_path,[FIRST,SECOND,THIRD],execute)
    assert called==[FIRST,SECOND] and result["state"]=="candidate_validated"
    assert result["integration_allowed"] is False
    lesson=json.loads((tmp_path/"learning-proposal.json").read_text())
    assert lesson["validated_head"]==SECOND and lesson["failed_attempts"][0]["head_sha"]==FIRST
    assert lesson["state"]=="pending-human-review" and lesson["memory_written"] is False
    assert lesson["causality_proven"] is False
    assert lesson["attempt_result_sha256"]==[cycle.read_report(tmp_path/f"attempt-{i}-result.json")[1] for i in (1,2)]
    assert not (tmp_path/"attempt-3-started.json").exists()
    assert json.loads((tmp_path/"attempt-1-result.json").read_text())["state"]=="check_failed"


def test_three_failures_exhaust_budget(tmp_path):
    result=run(tmp_path,[FIRST,SECOND,THIRD],lambda head:outcome(head,"check_failed"))
    assert result["state"]=="attempt_budget_exhausted"
    assert len(result["attempts"])==3 and result["learning_proposal"] is None


def test_environment_block_never_retries(tmp_path):
    result=run(tmp_path,[FIRST,SECOND],lambda head:outcome(head,"environment_or_export_blocked"))
    assert result["state"]=="blocked" and len(result["attempts"])==1


def test_decline_next_candidate_no_execution(tmp_path):
    called=[]
    def execute(head):
        called.append(head)
        return outcome(head,"check_failed")
    result=run(tmp_path,[FIRST,SECOND],execute,confirm=lambda request:request["attempt"]==1)
    assert called==[FIRST] and result["state"]=="operator_cancelled"


def test_revocation_never_publishes_success_or_lesson(tmp_path):
    revoked=False
    def check():
        if revoked:
            raise PermissionError("Revoked")
    def execute(head):
        nonlocal revoked
        revoked=True
        return outcome(head,"validated")
    with pytest.raises(PermissionError):
        run(tmp_path,[FIRST,SECOND],execute,check=check)
    assert (tmp_path/"attempt-1-started.json").exists()
    assert (tmp_path/"attempt-1-interrupted.json").exists()
    assert not (tmp_path/"attempt-1-result.json").exists()
    assert not (tmp_path/"result.json").exists()


@pytest.mark.parametrize("heads",[[],[FIRST,FIRST],[BASE],[FIRST,SECOND,THIRD,TRUSTED]])
def test_invalid_attempt_budget(tmp_path,heads):
    with pytest.raises(ValueError):
        run(tmp_path,heads,lambda *a:pytest.fail("invalid cycle"))


def test_evidence_no_overwrite_and_duplicate_json(tmp_path):
    tmp_path.chmod(0o700)
    cycle.publish(tmp_path,"result.json",{"original":True})
    with pytest.raises(FileExistsError):
        cycle.publish(tmp_path,"result.json",{"original":False})
    assert cycle.read_report(tmp_path/"result.json")[0]=={"original":True}
    (tmp_path/"duplicate.json").write_text('{"x":1,"x":2}')
    (tmp_path/"duplicate.json").chmod(0o600)
    with pytest.raises(ValueError):
        cycle.read_report(tmp_path/"duplicate.json")


def test_real_git_chain(tmp_path):
    repo=tmp_path/"repo"
    repo.mkdir()
    def git(*args):
        return subprocess.run(["/usr/bin/git","-C",str(repo),"-c","user.name=Fixture",
                               "-c","user.email=fixture@localhost",*args],check=True,
                              capture_output=True,text=True).stdout.strip()
    git("init","--quiet")
    commits=[]
    for message in ("base","first","second"):
        git("commit","--allow-empty","--quiet","-m",message)
        commits.append(git("rev-parse","HEAD"))
    cycle.validate_chain(repo,commits[0],commits[1:])
    with pytest.raises(subprocess.CalledProcessError):
        cycle.validate_chain(repo,commits[0],list(reversed(commits[1:])))


@pytest.mark.parametrize("extra",[
    {"base_sha":THIRD},{"attempt":99},{"controller_sha256":"0"*64},
    {"report_sha256":"not-a-digest"},{"service_unit":"other.service"},
    {"integration_allowed":True},
])
def test_attempt_cannot_override_authorized_identity(tmp_path,extra):
    with pytest.raises(ValueError,match="Invalid attempt evidence"):
        run(tmp_path,[FIRST],lambda head:{**outcome(head,"validated"),**extra})
    assert (tmp_path/"attempt-1-interrupted.json").exists()
    assert not (tmp_path/"attempt-1-result.json").exists()
    assert not (tmp_path/"result.json").exists()


def test_repair_runs_after_failed_evidence_and_before_second_approval(tmp_path):
    tmp_path.chmod(0o700)
    events=[]
    def execute(head):
        events.append(("execute",head))
        return outcome(head,"check_failed" if head==FIRST else "validated")
    def repair(failed):
        assert failed["head_sha"]==FIRST
        assert json.loads((tmp_path/"attempt-1-result.json").read_text())==failed
        assert not (tmp_path/"attempt-2-started.json").exists()
        events.append(("repair",FIRST))
        return SECOND
    def confirm(request):
        events.append(("confirm",request["head_sha"]))
        return True
    result=cycle.run_cycle(tmp_path,BASE,[FIRST],trusted_sha=TRUSTED,manifest_sha=HASH,
        execute=execute,confirm=confirm,check=lambda:None,repair=repair)
    assert events==[("confirm",FIRST),("execute",FIRST),("repair",FIRST),
                    ("confirm",SECOND),("execute",SECOND)]
    assert result["state"]=="candidate_validated"
    assert result["candidates"]==[FIRST,SECOND]
    assert json.loads((tmp_path/"cycle.json").read_text())["candidates"]==[FIRST]
    assert json.loads((tmp_path/"repair-result.json").read_text())["failed_report_sha256"]==outcome(FIRST,"check_failed")["report_sha256"]


@pytest.mark.parametrize("state",["validated","environment_or_export_blocked"])
def test_diagnostic_repair_never_runs_without_failed_check(tmp_path,state):
    tmp_path.chmod(0o700)
    result=cycle.run_cycle(tmp_path,BASE,[FIRST],trusted_sha=TRUSTED,manifest_sha=HASH,
        execute=lambda head:outcome(head,state),confirm=lambda _:True,check=lambda:None,
        repair=lambda _:pytest.fail("No repair permitted"))
    assert len(result["attempts"])==1
    assert not (tmp_path/"repair-result.json").exists()


@pytest.mark.parametrize("head",[BASE,FIRST,"invalid"])
def test_invalid_diagnostic_repair_never_runs_second_attempt(tmp_path,head):
    tmp_path.chmod(0o700)
    with pytest.raises(ValueError,match="Invalid diagnostic repair commit"):
        cycle.run_cycle(tmp_path,BASE,[FIRST],trusted_sha=TRUSTED,manifest_sha=HASH,
            execute=lambda candidate:outcome(candidate,"check_failed"),
            confirm=lambda _:True,check=lambda:None,repair=lambda _:head)
    assert not (tmp_path/"attempt-2-started.json").exists()


def test_diagnostic_repair_requires_single_initial_head(tmp_path):
    tmp_path.chmod(0o700)
    with pytest.raises(ValueError,match="exactly one initial candidate"):
        cycle.run_cycle(tmp_path,BASE,[FIRST,SECOND],trusted_sha=TRUSTED,manifest_sha=HASH,
            execute=lambda _:pytest.fail("Unexpected execution"),
            confirm=lambda _:True,check=lambda:None,repair=lambda _:SECOND)


@pytest.mark.parametrize("raw", [
    b'{"extra":NaN}', b'{"extra":Infinity}', b'{"extra":-Infinity}',
    b'{"extra":1e999}', b'{"extra":-1e999}',
    b'{"nested":{"x":1,"x":2}}',
    b'{"extra":' + b'['*32 + b'0' + b']'*32 + b'}',
    b'{"extra":' + b'['*2000 + b'0' + b']'*2000 + b'}',
])
def test_cycle_rejects_ambiguous_evidence(tmp_path, raw):
    path=tmp_path/"report.json"
    path.write_bytes(raw)
    path.chmod(0o600)
    with pytest.raises(ValueError,match="evidence JSON"):
        cycle.read_report(path)


def test_cycle_evidence_depth_and_string_escaping(tmp_path):
    value={"text": '[{"' * 2000 + ']}' * 2000}
    raw=json.dumps(value).encode()
    path=tmp_path/"report.json"
    path.write_bytes(raw)
    path.chmod(0o600)
    assert cycle.read_report(path)==(value,cycle.digest(raw))
    raw=b'{"extra":'+b'['*31+b'0'+b']'*31+b'}'
    path.write_bytes(raw)
    assert cycle.read_report(path)[1]==cycle.digest(raw)


def test_cycle_rejects_replaced_report(tmp_path, monkeypatch):
    import os
    path=tmp_path/"report.json"
    replacement=tmp_path/"replacement"
    for file in (path,replacement):
        file.write_text('{"ok":true}')
        file.chmod(0o600)
    real_lstat=Path.lstat
    def replace_on_check(self,*args,**kwargs):
        if self==path and replacement.exists():
            os.replace(replacement,path)
        return real_lstat(self,*args,**kwargs)
    monkeypatch.setattr(Path,"lstat",replace_on_check)
    with pytest.raises(PermissionError,match="report changed"):
        cycle.read_report(path)


@pytest.mark.parametrize("number",[float("nan"),float("inf"),float("-inf")])
def test_cycle_never_publishes_nonfinite_evidence(tmp_path, number):
    tmp_path.chmod(0o700)
    with pytest.raises(ValueError):
        cycle.publish(tmp_path,"result.json",{"number":number})
    assert list(tmp_path.iterdir())==[]


def test_success_with_export_error_is_refused():
    with pytest.raises(ValueError,match="Incomplete or inconsistent"):
        classify({**report(),"export_error":"RuntimeError"},
                 verify=lambda _:pytest.fail("contradictory success"))


@pytest.mark.parametrize("state,extra",[
    ("validated",{"artifact":None}),
    ("validated",{"failed_check":"backend"}),
    ("validated",{"exit_code":0}),
    ("validated",{"artifact":{"format":"nexus-local-release-v1","name":SECOND+"-"+"2"*32,"sha256":HASH,"packaged_health":True}}),
    ("check_failed",{"exit_code":False}),
    ("check_failed",{"exit_code":0}),
    ("check_failed",{"failed_check":None}),
    ("check_failed",{"failed_check":"arbitrary"}),
    ("check_failed",{"artifact":{}}),
    ("environment_or_export_blocked",{"failed_check":"frontend"}),
    ("environment_or_export_blocked",{"artifact":{}}),
    ("validated",{"service_unit":None}),
])
def test_contradictory_attempt_never_publishes_result(tmp_path,state,extra):
    with pytest.raises(ValueError,match="Invalid attempt evidence"):
        run(tmp_path,[FIRST],lambda head:{**outcome(head,state),**extra})
    assert (tmp_path/"attempt-1-interrupted.json").exists()
    assert not (tmp_path/"attempt-1-result.json").exists()
    assert not (tmp_path/"learning-proposal.json").exists()


@pytest.mark.parametrize("field",["report_sha256","service_unit"])
def test_later_attempt_cannot_reuse_failure_identity(tmp_path,field):
    def execute(head):
        if head==FIRST:
            return outcome(head,"check_failed")
        return {**outcome(head,"validated"),field:outcome(FIRST,"check_failed")[field]}
    with pytest.raises(ValueError,match="Invalid attempt evidence"):
        run(tmp_path,[FIRST,SECOND],execute)
    assert (tmp_path/"attempt-1-result.json").exists()
    assert not (tmp_path/"attempt-2-result.json").exists()
    assert not (tmp_path/"learning-proposal.json").exists()


def test_changed_attempt_record_blocks_pending_lesson(tmp_path,monkeypatch):
    publish=cycle.publish
    def changed(directory,name,record):
        digest=publish(directory,name,record)
        if name=="attempt-2-result.json":
            path=directory/"attempt-1-result.json"
            path.write_bytes(path.read_bytes()+b" ")
        return digest
    monkeypatch.setattr(cycle,"publish",changed)
    with pytest.raises(PermissionError,match="Attempt evidence changed"):
        run(tmp_path,[FIRST,SECOND],lambda head:outcome(head,"check_failed" if head==FIRST else "validated"))
    assert not (tmp_path/"learning-proposal.json").exists()
    assert not (tmp_path/"result.json").exists()


def test_confirmation_cannot_mutate_attempt_identity(tmp_path):
    def confirm(request):
        request["head_sha"]=SECOND
        request["integration_allowed"]=True
        return True
    result=run(tmp_path,[FIRST],lambda head:outcome(head,"validated"),confirm=confirm)
    assert result["attempts"][0]["head_sha"]==FIRST
    assert result["attempts"][0]["integration_allowed"] is False
