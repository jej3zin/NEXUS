#!/usr/bin/env python3
"""Human-supervised full-stack correction cycle; no candidate promotion.

Invoke ONLY from a separately reviewed trusted checkout, with Python -I -B.
Candidate commits are data to the protected Local CI executor.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from uuid import uuid4

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SHA=re.compile(r"[0-9a-f]{40}")
DIGEST=re.compile(r"[0-9a-f]{64}")
UNIT=re.compile(r"nexus-validation-[0-9a-f]{32}\.service")
MAX_ATTEMPTS=3
MAX_REPORT=262144
MAX_EVIDENCE_DEPTH=32
PROTECTED=(
    "scripts/local-ci/development-cycle.py",
    "scripts/local-ci/cognitive-cycle.py",
    "scripts/local-ci/validate-candidate.py",
    "scripts/local-ci/validation-plan.py",
    "scripts/local-ci/sandbox-check.py",
    "scripts/local-ci/offline-bundle.py",
    "scripts/local-ci/export_release.py",
    "scripts/local-ci/package-health.py",
    "scripts/local-ci/release_integrity.py",
    "apps/backend/nexus/local_update_supervisor.py",
    "apps/backend/nexus/local_update_guardian.py",
    "apps/backend/nexus/local_update_policy.py",
    "apps/backend/nexus/guardian.py",
    "apps/backend/nexus/guardian_storage.py",
    "apps/backend/nexus/managed_guardian.py",
    "apps/backend/nexus/developer_access.py",
    "apps/backend/nexus/developer_task_controller.py",
)


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate report field")
        result[key]=value
    return result


def strict_evidence_json(raw):
    """Reject ambiguous evidence even when its raw bytes are explicitly pinned."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate evidence key")
            result[key] = value
        return result

    def nonfinite(_):
        raise ValueError("Nonfinite evidence value")

    try:
        # A runtime recursion limit is not a data contract. Bound nesting
        # before decoding, without counting brackets in JSON strings.
        source = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        depth = 0
        quoted = False
        escaped = False
        for char in source:
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char in "[{":
                depth += 1
                if depth > MAX_EVIDENCE_DEPTH:
                    raise ValueError("Evidence nesting exceeds limit")
            elif char in "]}":
                depth -= 1
                if depth < 0:
                    raise ValueError("Invalid evidence structure")
        def finite_float(value):
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("Nonfinite evidence value")
            return number

        return json.loads(source, object_pairs_hook=unique,
                          parse_constant=nonfinite, parse_float=finite_float)
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid or ambiguous evidence JSON") from error


def git(repo,*args):
    return subprocess.run(["/usr/bin/git","--no-pager","--no-replace-objects","-C",str(repo),
                           "-c","core.hooksPath=/dev/null","-c","core.fsmonitor=false",
                           "-c","protocol.allow=never",*args],
                          env={"PATH":"/usr/bin:/bin","HOME":"/nonexistent","LC_ALL":"C",
                               "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null",
                               "GIT_NO_LAZY_FETCH":"1","GIT_ALLOW_PROTOCOL":""},
                          stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=30).stdout


def private(path):
    path=Path(path)
    info=path.lstat()
    if (path.resolve(strict=True)!=path or not stat.S_ISDIR(info.st_mode)
            or info.st_uid!=os.getuid() or info.st_mode & 0o077):
        raise PermissionError("Private canonical directory required")
    return path


def read_report(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        before=os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.getuid()
                or before.st_mode & 0o077 or before.st_nlink!=1
                or not 0<before.st_size<=MAX_REPORT):
            raise PermissionError("Unsafe validation report")
        raw=stream.read(MAX_REPORT+1)
        after=os.fstat(stream.fileno())
        current=Path(path).lstat()
        if (len(raw)!=before.st_size or len(raw)>MAX_REPORT or
                (before.st_mtime_ns,before.st_ctime_ns)!=(after.st_mtime_ns,after.st_ctime_ns) or
                (after.st_dev,after.st_ino,after.st_mtime_ns,after.st_ctime_ns)!=
                (current.st_dev,current.st_ino,current.st_mtime_ns,current.st_ctime_ns)):
            raise PermissionError("Validation report changed")
    result=strict_evidence_json(raw)
    if not isinstance(result,dict):
        raise ValueError("Invalid validation report")
    return result,digest(raw)


def protected_manifest(trusted_sha):
    if not isinstance(trusted_sha,str) or not SHA.fullmatch(trusted_sha):
        raise ValueError("Exact trusted controller commit required")
    # Bind the full host-imported backend package, not merely entry points.
    names=git(ROOT,"ls-tree","-r","--name-only",trusted_sha,"apps/backend/nexus").decode().splitlines()
    paths=sorted(set(PROTECTED)|{name for name in names if name.endswith(".py")})
    actual={p.relative_to(ROOT).as_posix() for p in (ROOT/"apps/backend/nexus").rglob("*.py")}
    if actual!={p for p in paths if p.startswith("apps/backend/nexus/")}:
        raise PermissionError("Unexpected host controller Python module")
    manifest={}
    for name in paths:
        path=ROOT/name
        if (not stat.S_ISREG(path.lstat().st_mode) or path.resolve(strict=True)!=path
                or path.read_bytes()!=git(ROOT,"show",trusted_sha+":"+name)):
            raise PermissionError("Trusted controller mismatch: "+name)
        manifest[name]=digest(path.read_bytes())
    return manifest


def validate_chain(repo,base,heads):
    if (not isinstance(heads,(list,tuple)) or not 1<=len(heads)<=MAX_ATTEMPTS
            or not all(isinstance(s,str) and SHA.fullmatch(s) for s in (base,*heads))
            or len(set((base,*heads)))!=len(heads)+1):
        raise ValueError("One to three distinct exact candidate commits required")
    previous=base
    for head in heads:
        git(repo,"cat-file","-e",head+"^{commit}")
        git(repo,"merge-base","--is-ancestor",previous,head)
        previous=head


def classify(report,*,base,head,unit,executor_sha,checks,exit_code,verify_artifact):
    """Only complete, ordered, exact executor evidence can pass this gate."""
    if (not UNIT.fullmatch(unit) or report.get("service_unit")!=unit
            or report.get("base_sha")!=base or report.get("head_sha")!=head
            or report.get("executor_sha256")!=executor_sha
            or report.get("integration_allowed") is not False
            or type(exit_code) is not int):
        raise ValueError("Validation identity or authority mismatch")
    rows=report.get("results")
    if not isinstance(rows,list) or len(rows)>len(checks):
        raise ValueError("Invalid validation results")
    for index,row in enumerate(rows):
        expected=checks[index]
        if (not isinstance(row,dict) or set(row)!={"name","argv","exit_code"}
                or row["name"]!=expected["name"] or row["argv"]!=expected["argv"]
                or type(row["exit_code"]) is not int or not -255<=row["exit_code"]<=255):
            raise ValueError("Unexpected validation check")
        if row["exit_code"]!=0 and index!=len(rows)-1:
            raise ValueError("Execution continued after failed check")
    preflight=report.get("preflight")
    if not isinstance(preflight,dict) or type(preflight.get("ready")) is not bool:
        raise ValueError("Invalid validation preflight")
    graphics=preflight.get("graphics")
    # Early reports and historical fixtures may omit graphics, but an
    # explicit graphics probe must be coherent with any subsequent checks.
    if "graphics" in preflight and (not isinstance(graphics,dict)
            or type(graphics.get("ready")) is not bool):
        raise ValueError("Invalid graphics preflight")
    ready=preflight["ready"] and (graphics is None or graphics["ready"])
    artifact=report.get("artifact")
    export_error=report.get("export_error")
    if exit_code==0:
        if (report.get("state")!="checks_completed" or export_error is not None
                or not ready or len(rows)!=len(checks)
                or any(r["exit_code"]!=0 for r in rows) or not isinstance(artifact,dict)
                or set(artifact)!={"format","name","sha256","packaged_health"}
                or artifact.get("format")!="nexus-local-release-v1"
                or artifact.get("packaged_health") is not True
                or not isinstance(artifact.get("name"),str)
                or not re.fullmatch(head+r"-[0-9a-f]{32}",artifact["name"])
                or not isinstance(artifact.get("sha256"),str)
                or not DIGEST.fullmatch(artifact["sha256"])):
            raise ValueError("Incomplete or inconsistent successful validation")
        verify_artifact(artifact)
        return {"state":"validated","failed_check":None,"artifact":artifact}
    if report.get("state")!="blocked" or artifact is not None:
        raise ValueError("Inconsistent blocked validation")
    if not ready:
        # The executor cannot reach any check or export after preflight denial.
        if rows or export_error is not None:
            raise ValueError("Evidence contradicts blocked preflight")
    elif rows and rows[-1]["exit_code"]!=0:
        if export_error is not None:
            raise ValueError("Export evidence contradicts failed check")
        # Setup/cache, compiler and smoke infrastructure errors are not
        # automatically diagnosed as code bugs. Human reviews the evidence.
        return {"state":"check_failed","failed_check":rows[-1]["name"],
                "exit_code":rows[-1]["exit_code"],"artifact":None}
    elif (not rows or len(rows)!=len(checks) or not isinstance(export_error,str)
            or not export_error.strip()):
        # A ready executor that stops before the end must report a failed
        # check. After all checks pass, only a reported export error blocks.
        raise ValueError("Incomplete or inconsistent blocked validation")
    return {"state":"environment_or_export_blocked","failed_check":None,"artifact":None}


def publish(directory,name,record):
    private(directory)
    if not re.fullmatch(r"[a-z0-9-]+\.json",name):
        raise ValueError("Invalid evidence filename")
    target=directory/name
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=directory,prefix=".cycle-",delete=False) as stream:
            temporary=Path(stream.name)
            raw=canonical(record)
            if len(raw)>MAX_REPORT:
                raise ValueError("Cycle evidence exceeds capacity")
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary,target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return digest(raw)


def validate_attempt(outcome, head, previous):
    """Check the internal trusted adapter contract before recording a lesson.

    This does not replace independent executor report and artifact verification.
    """
    if (not isinstance(outcome,dict) or outcome.get("state") not in
            {"validated","check_failed","environment_or_export_blocked"}
            or outcome.get("head_sha")!=head
            or not isinstance(outcome.get("report_sha256"),str)
            or not DIGEST.fullmatch(outcome["report_sha256"])
            or not isinstance(outcome.get("service_unit"),str)
            or not UNIT.fullmatch(outcome["service_unit"])
            or any(o["report_sha256"]==outcome["report_sha256"]
                   or o["service_unit"]==outcome["service_unit"] for o in previous)):
        raise ValueError("Invalid attempt evidence")
    expected={"state","head_sha","failed_check","artifact","report_sha256","service_unit"}
    state=outcome["state"]
    if state=="check_failed":
        if (set(outcome)!=expected|{"exit_code"} or outcome["artifact"] is not None
                or not isinstance(outcome["failed_check"],str)
                or outcome["failed_check"] not in {"backend","local_ci","frontend","rust","release","native_smoke"}
                or type(outcome["exit_code"]) is not int
                or not -255<=outcome["exit_code"]<=255 or outcome["exit_code"]==0):
            raise ValueError("Invalid attempt evidence")
    elif state=="environment_or_export_blocked":
        if set(outcome)!=expected or outcome["failed_check"] is not None or outcome["artifact"] is not None:
            raise ValueError("Invalid attempt evidence")
    else:
        artifact=outcome.get("artifact")
        if (set(outcome)!=expected or outcome["failed_check"] is not None
                or not isinstance(artifact,dict)
                or set(artifact)!={"format","name","sha256","packaged_health"}
                or artifact["format"]!="nexus-local-release-v1" or artifact["packaged_health"] is not True
                or not isinstance(artifact["name"],str)
                or not re.fullmatch(head+r"-[0-9a-f]{32}",artifact["name"])
                or not isinstance(artifact["sha256"],str) or not DIGEST.fullmatch(artifact["sha256"])):
            raise ValueError("Invalid attempt evidence")


def run_cycle(directory,base,heads,*,trusted_sha,manifest_sha,confirm,execute,check,repair=None):
    """Each attempt requires fresh authorization; immutable events survive interruption."""
    if (not 1<=len(heads)<=MAX_ATTEMPTS or len(set((base,*heads)))!=len(heads)+1
            or not all(isinstance(s,str) and SHA.fullmatch(s) for s in (base,*heads,trusted_sha))
            or not isinstance(manifest_sha,str) or not DIGEST.fullmatch(manifest_sha)):
        raise ValueError("Invalid cycle identity")
    if repair is not None and (not callable(repair) or len(heads)!=1):
        raise ValueError("Diagnostic repair requires exactly one initial candidate")
    heads=list(heads)
    directory=private(directory)
    cycle={"version":1,"cycle_id":directory.name,"trusted_sha":trusted_sha,
           "controller_sha256":manifest_sha,"base_sha":base,"candidates":list(heads),
           "network_allowed":False,"integration_allowed":False}
    if repair is not None:
        cycle["repair_after_failure"]=True
    # Pin the exact bytes of the bounded receipt chain in memory. Reuse the
    # private, strict reader; no new journal, recovery authority or schema.
    receipts=[]
    def save_receipt(name,record):
        expected_sha=digest(canonical(record))
        if publish(directory,name,record)!=expected_sha:
            raise PermissionError("Attempt evidence changed during publication")
        receipts.append((name,expected_sha,record))
        return expected_sha

    def verify_receipts():
        check()
        for name,expected_sha,record in receipts:
            stored,actual_sha=read_report(directory/name)
            if actual_sha!=expected_sha or stored!=record:
                raise PermissionError("Attempt evidence changed: "+name)
        check()

    save_receipt("cycle.json",cycle)
    outcomes=[]
    attempt_digests=[]
    state="attempt_budget_exhausted"
    for index,head in enumerate(heads,1):
        verify_receipts()
        request={"attempt":index,"base_sha":base,"head_sha":head,
                 "previous_attempt":outcomes[-1]["head_sha"] if outcomes else None,
                 "controller_sha256":manifest_sha,"integration_allowed":False}
        confirmed=confirm(dict(request))
        verify_receipts()
        if confirmed is not True:
            state="operator_cancelled"
            break
        save_receipt(f"attempt-{index}-started.json",{**request,"started_at":now()})
        try:
            verify_receipts()
            outcome=execute(head)
            verify_receipts()
            validate_attempt(outcome,head,outcomes)
            # Detach mutable nested adapter objects before storing evidence.
            outcome=strict_evidence_json(canonical(outcome))
            validate_attempt(outcome,head,outcomes)
            outcome={**outcome,**request,"finished_at":now(),"integration_allowed":False}
        except Exception as exc:
            # An interrupted service cannot produce a passing result. Do not retry.
            publish(directory,f"attempt-{index}-interrupted.json",
                    {**request,"state":"interrupted","error_type":type(exc).__name__,"finished_at":now()})
            raise
        attempt_digests.append(save_receipt(f"attempt-{index}-result.json",outcome))
        outcomes.append(outcome)
        verify_receipts()
        if outcome["state"]=="validated":
            state="candidate_validated"
            break
        if outcome["state"]!="check_failed":
            state="blocked"
            break
        if repair is not None and index==1:
            # Only one later candidate may be generated, after the first
            # failure is verified and durably recorded. Never retry a block.
            verify_receipts()
            next_head=repair(dict(outcome))
            verify_receipts()
            if not isinstance(next_head,str) or not SHA.fullmatch(next_head) or next_head in {base,head}:
                raise ValueError("Invalid diagnostic repair commit")
            save_receipt("repair-result.json",{"base_sha":head,"head_sha":next_head,
                    "failed_report_sha256":outcome["report_sha256"],"integration_allowed":False})
            heads.append(next_head)
    verify_receipts()
    lesson=None
    if state=="candidate_validated" and len(outcomes)>1:
        lesson={"state":"pending-human-review","kind":"correction",
                "failed_attempts":[{"head_sha":o["head_sha"],"failed_check":o["failed_check"],
                                    "report_sha256":o["report_sha256"]} for o in outcomes[:-1]],
                "validated_head":outcomes[-1]["head_sha"],
                "validated_report_sha256":outcomes[-1]["report_sha256"],
                "claim":"A later candidate passed the selected gate; causal correction requires review.",
                "attempt_result_sha256":list(attempt_digests),
                "causality_proven":False,"memory_written":False,"integration_allowed":False}
        save_receipt("learning-proposal.json",lesson)
        verify_receipts()
    result={**cycle,"candidates":list(heads),"state":state,"attempts":outcomes,"learning_proposal":lesson,
            "finished_at":now(),"integration_allowed":False}
    publish(directory,"result.json",result)
    return result


def load(name):
    spec=importlib.util.spec_from_file_location(name.replace("-","_"),HERE/(name+".py"))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def confirm(request):
    print("NEXUS — validação isolada do candidato; sem merge, instalação ou alteração do código ativo.")
    print(json.dumps(request,ensure_ascii=True,sort_keys=True))
    return input("Digite YES para autorizar esta tentativa: ")=="YES"


def execute_validation(repo, base, head, reports, guardian, check, *,
                       trusted_sha, manifest, on_unit=None):
    """Shared trusted executor adapter, including independent artifact checks."""
    from nexus.local_update_guardian import ACTION, CONSUMER, scope
    from nexus.local_update_policy import Candidate
    from nexus.local_update_supervisor import supervise_unit
    check()
    if protected_manifest(trusted_sha) != manifest:
        raise PermissionError("Trusted controller changed")
    candidate = Candidate(base, head)
    approval = guardian.approve(ACTION, scope(candidate), consumer=CONSUMER)
    units = []
    def remember(unit):
        units.append(unit)
        if on_unit is not None:
            on_unit(unit)
    command = (sys.executable, "-I", "-B", str(HERE/"validate-candidate.py"),
               "--repo", str(repo), "--base", base, "--head", head,
               "--report-dir", str(reports), "--export-release")
    code = supervise_unit(guardian, candidate, approval, command,
                          on_unit=remember, check_admission=check)
    if len(units) != 1 or not UNIT.fullmatch(units[0]):
        raise ValueError("Missing exact supervised unit")
    unit = units[0]
    report, report_sha = read_report(reports/("report-"+unit.removesuffix(".service")+".json"))
    checked = datetime.fromisoformat(report["checked_at"])
    if checked.tzinfo is None or not 0 <= (datetime.now(timezone.utc)-checked).total_seconds() <= 300:
        raise ValueError("Stale validation report")
    if protected_manifest(trusted_sha) != manifest:
        raise PermissionError("Trusted controller changed")
    planner, integrity = load("validation-plan"), load("release_integrity")
    checks = [{"name":name,"argv":list(argv)} for name,_,argv in planner.CHECKS]
    outcome = classify(report, base=base, head=head, unit=unit,
        executor_sha=manifest["scripts/local-ci/validate-candidate.py"],
        checks=checks, exit_code=code,
        verify_artifact=lambda artifact: integrity.verify_release(
            reports/"artifacts"/artifact["name"], artifact["sha256"]))
    check()
    return {**outcome, "head_sha":head, "report_sha256":report_sha, "service_unit":unit}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--trusted-sha",required=True)
    parser.add_argument("--base",required=True)
    parser.add_argument("--heads",nargs="+",required=True)
    parser.add_argument("--state",type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        if os.getuid()==0 or not sys.stdin.isatty() or not sys.stdout.isatty() or not sys.flags.isolated:
            raise PermissionError("Normal-user interactive isolated Python required (-I -B)")
        os.umask(0o077)
        repo=args.repo.resolve(strict=True)
        if repo==ROOT:
            raise PermissionError("Separate candidate checkout required")
        manifest=protected_manifest(args.trusted_sha)
        manifest_sha=digest(canonical(manifest))
        validate_chain(repo,args.base,args.heads)
        state=private(args.state.absolute())
        private(state/"offline-bundle")
        reports=state/"development-reports"
        reports.mkdir(mode=0o700,exist_ok=True)
        private(reports)
        cycles=state/"development-cycles"
        cycles.mkdir(mode=0o700,exist_ok=True)
        private(cycles)
        directory=cycles/("cycle-"+uuid4().hex)
        directory.mkdir(mode=0o700)
        publish(directory,"controller-manifest.json",manifest)
        sys.path.insert(0,str(ROOT/"apps/backend"))
        from nexus.developer_task_controller import open_managed_controller
        from nexus.developer_access import managed_operation
        from nexus.local_update_guardian import ACTION
        root,guardian=open_managed_controller({ACTION})
        with managed_operation(root,guardian) as admission:
            def check():
                admission()
            def execute(head):
                return execute_validation(repo,args.base,head,reports,guardian,check,
                    trusted_sha=args.trusted_sha,manifest=manifest)
            result=run_cycle(directory,args.base,args.heads,trusted_sha=args.trusted_sha,
                             manifest_sha=manifest_sha,confirm=confirm,execute=execute,check=check)
        print(json.dumps(result,ensure_ascii=True,sort_keys=True))
        print("Cycle:",directory)
        return 0 if result["state"]=="candidate_validated" else 1
    except Exception as error:
        print(json.dumps({"state":"blocked","error":str(error)[:512],
                          "integration_allowed":False},ensure_ascii=True),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
