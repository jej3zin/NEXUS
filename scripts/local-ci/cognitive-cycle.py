#!/usr/bin/env python3
"""Trusted bridge from a bounded cognitive patch to full-tree validation.

The model sees only reviewed selected files. The full candidate is assembled
with Git plumbing in an independent bare repository, never the live checkout.
No merge, installation, deployment, or automatically approved learning.
"""
import argparse
import asyncio
from contextlib import nullcontext
import importlib.util
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location("development_cycle", HERE/"development-cycle.py")
cycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)

GIT_ENV = {"PATH":"/usr/bin:/bin","HOME":"/nonexistent","LC_ALL":"C",
           "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null",
           "GIT_NO_LAZY_FETCH":"1","GIT_ALLOW_PROTOCOL":"",
           "GIT_AUTHOR_NAME":"NEXUS Cognitive Review","GIT_AUTHOR_EMAIL":"review@localhost",
           "GIT_COMMITTER_NAME":"NEXUS Cognitive Review","GIT_COMMITTER_EMAIL":"review@localhost"}
GIT = ["/usr/bin/git","--no-pager","--no-replace-objects",
       "-c","core.hooksPath=/dev/null","-c","core.fsmonitor=false",
       "-c","protocol.allow=never","-c","gc.auto=0"]
SHA = cycle.SHA
FIXTURE_PATH = "apps/desktop/src/chatReactions.ts"
FIXTURE_OLD = b"if (reaction === undefined) delete next[side];"
FIXTURE_BAD = b'if (reaction === undefined) delete next["assistant"];'
FIXTURE_GOAL = ("Fix setReaction: when reaction is undefined, remove only the reaction "
                "for the supplied side, preserving the other side. Replace only the "
                "single defective deletion line; preserve its single-line form, "
                "indentation, punctuation and all other source lines.")


def git(repo, *args, data=None, index=None, local_fetch=False, timeout=120):
    env = dict(GIT_ENV)
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    if local_fetch:
        env["GIT_ALLOW_PROTOCOL"] = "file"
    result = subprocess.run([*GIT,"-C",str(repo),*args], env=env, input=data,
                            capture_output=True, check=True, timeout=timeout, umask=0o077)
    if len(result.stdout)>16*1024**2:
        raise ValueError("Git output exceeds bridge capacity")
    return result.stdout


def oid(raw):
    text = raw.decode("ascii").strip()
    if not SHA.fullmatch(text):
        raise ValueError("Expected exact Git object identity")
    return text


def initialize_repo(trusted, target, base):
    if not SHA.fullmatch(base):
        raise ValueError("Exact base commit required")
    trusted = Path(trusted).resolve(strict=True)
    target = Path(target)
    cycle.private(target.parent)
    if os.path.lexists(target) or target.resolve().is_relative_to(trusted):
        raise PermissionError("Independent new candidate repository required")
    target.mkdir(mode=0o700)
    git(target,"init","--bare","--quiet","--object-format=sha1","--template=")
    # The only admitted transport is a local path from the reviewed checkout.
    git(target,"fetch","--no-tags","--no-write-fetch-head","--no-auto-maintenance",
        str(trusted),base,local_fetch=True)
    if git(target,"cat-file","-t",base).strip()!=b"commit":
        raise ValueError("Base is not a commit")
    git(target,"update-ref","refs/heads/base",base,"0"*40)
    return target


def read_blob(repo, head, path):
    from nexus.developer_cognition import ALLOWED_PATHS
    if not SHA.fullmatch(head) or path not in ALLOWED_PATHS:
        raise ValueError("Unapproved source identity")
    entry = git(repo,"ls-tree","-z",head,"--",path)
    match = re.fullmatch(rb"100644 blob ([0-9a-f]{40})\t([^\x00]+)\x00",entry)
    if not match or match[2].decode("ascii") != path:
        raise ValueError("Expected one ordinary reviewed source blob")
    blob = match[1].decode("ascii")
    size = int(git(repo,"cat-file","-s",blob))
    if not 0<size<=1024**2:
        raise ValueError("Source blob exceeds limits")
    data = git(repo,"cat-file","blob",blob)
    if len(data)!=size:
        raise ValueError("Source blob size mismatch")
    return data


def commit_changes(repo, base, before, after, check, *, ref, message, publication=nullcontext):
    from nexus.developer_cognition import ALLOWED_PATHS
    from nexus.developer_patch import text_lines
    if (not SHA.fullmatch(base) or not 1<=len(before)<=2
            or set(before)!=set(after) or not set(before)<=ALLOWED_PATHS
            or ref not in {"seed","candidate"}):
        raise ValueError("Invalid full-tree candidate scope")
    index = repo.parent/("index-"+uuid4().hex)
    try:
        check()
        git(repo,"read-tree",base,index=index)
        for path in sorted(before):
            check()
            if read_blob(repo,base,path)!=before[path] or before[path]==after[path]:
                raise PermissionError("Source changed or empty correction")
            if not isinstance(after[path],bytes) or not 0<len(after[path])<=1024**2:
                raise ValueError("Invalid candidate blob")
            text_lines(after[path])
            blob = oid(git(repo,"hash-object","-w","--stdin",data=after[path]))
            git(repo,"update-index","--cacheinfo","100644",blob,path,index=index)
        tree = oid(git(repo,"write-tree",index=index))
        head = oid(git(repo,"commit-tree",tree,"-p",base,data=(message+"\n").encode("ascii")))
        if git(repo,"rev-list","--parents","-n","1",head).split()!=[head.encode(),base.encode()]:
            raise ValueError("Candidate parent mismatch")
        paths = git(repo,"diff-tree","--no-commit-id","--name-only","-r","-z",
                    "--no-renames",base,head)
        if set(paths.rstrip(b"\0").decode("ascii").split("\0"))!=set(after):
            raise PermissionError("Candidate tree escapes selected paths")
        for path,value in after.items():
            if read_blob(repo,head,path)!=value:
                raise PermissionError("Candidate blob mismatch")
        check()
        with publication():
            check()
            git(repo,"update-ref","refs/heads/"+ref,head,"0"*40,timeout=5)
        check()
        return head
    finally:
        index.unlink(missing_ok=True)


def archive_selected(path, files):
    from nexus.developer_patch import digest
    with path.open("xb") as stream:
        os.fchmod(stream.fileno(),0o600)
        with tarfile.open(fileobj=stream,mode="w") as archive:
            for name,data in sorted(files.items()):
                item=tarfile.TarInfo(name)
                item.mode=0o600
                item.size=len(data)
                archive.addfile(item,io.BytesIO(data))
    return digest(path.read_bytes())


def verified_changes(proposal, before, receipt, check):
    from nexus.developer_cognition import canonical
    from nexus.developer_patch import apply_exact, digest
    if (not isinstance(proposal,dict) or proposal.get("source_receipt_sha256")!=receipt
            or proposal.get("authorization_to_execute") is not False
            or proposal.get("source_written") is not False
            or proposal.get("tests_executed") is not False):
        raise PermissionError("No inert verified proposal")
    raw=proposal["patch"].encode("utf-8")
    evidence={k:v for k,v in proposal.items() if k not in {"patch","proposal_sha256"}}
    if (digest(raw)!=proposal["patch_sha256"]
            or digest(canonical(evidence))!=proposal["proposal_sha256"]):
        raise PermissionError("Proposal evidence digest mismatch")
    changes=apply_exact(raw,before,check)
    if not changes or not set(changes)<=set(before) or any(v is None for v in changes.values()):
        raise ValueError("Proposal escapes full-tree source scope")
    observed=[{"path":p,"before_sha256":digest(before[p]),"after_sha256":digest(v)}
              for p,v in sorted(changes.items())]
    if proposal["changes"]!=observed:
        raise PermissionError("Proposal change manifest mismatch")
    return changes


async def prepare(root, guardian, catalog, repo, base, paths, goal, name, model_digest,
                  directory, *, confirm, infer=None, admit_changes=None, experience_ids=None,
                  retry_rejected=False, indexed=False, target_line=None,
                  diagnostic_retry_check=None):
    """Import selected blobs; optionally retry one exact-edit rejection, never execution."""
    from nexus import developer_learning as learning, developer_patch as patch, developer_cognition as cognition
    from nexus.learning import LearningStore
    if type(retry_rejected) is not bool or (retry_rejected and not experience_ids):
        raise ValueError("Retry requires explicitly selected approved experiences")
    if diagnostic_retry_check is not None and (
            not callable(diagnostic_retry_check) or retry_rejected or experience_ids
            or indexed or target_line is not None or paths!=[FIXTURE_PATH]
            or not callable(admit_changes)):
        raise ValueError("Diagnostic retry requires the isolated exact fixture scope")
    from nexus.developer_access import managed_operation
    from nexus.developer_import import stage_import
    from nexus.developer_sandbox import workspace_lock
    source="cycle-"+uuid4().hex
    with managed_operation(root,guardian) as check:
        before={p:read_blob(repo,base,p) for p in paths}
        if len(before)!=len(paths) or not 1<=len(before)<=2:
            raise ValueError("Invalid candidate path count")
        archive=directory/"selected.tar"
        archive_sha=archive_selected(archive,before)
        try:
            stage_import(root,guardian,source,archive,archive_sha,
                         confirm=lambda scope:confirm({"operation":"import","scope":scope}))
        finally:
            archive.unlink(missing_ok=True)
        receipt=patch.digest((root/"source-imports"/source/"receipt.json").read_bytes())
        learned=await learning.observe(root,guardian,catalog,source=source,receipt=receipt,
            paths=paths,goal=goal,name=name,digest=model_digest,
            confirm=lambda title,evidence:confirm({"operation":"observation","title":title,"evidence":evidence}),
            infer=infer,experience_ids=experience_ids,indexed=indexed,target_line=target_line)
        retry_link=None
        if learned["proposal"] is None and (retry_rejected or diagnostic_retry_check is not None):
            rejected=learned["observation"]
            reason=rejected.get("rejection_reason")
            if (reason in cognition.RETRY_FEEDBACK and
                    (diagnostic_retry_check is None or reason=="no_edits")):
                if ("experience_reuse" in rejected)!=(diagnostic_retry_check is None):
                    raise PermissionError("Unexpected retry experience scope")
                first=learned["learning"]
                retry_goal=cognition.retry_goal(goal,reason)
                def check_first():
                    check()
                    if diagnostic_retry_check is not None:
                        diagnostic_retry_check()
                    item=LearningStore(root/"nexus.db").get(first["id"])
                    if (item["state"]!="pending" or
                        learning.verify_stored_observation(item["id"],item["kind"],
                            item["content"],item["source"],item["confidence"])!=rejected
                        or learning.observation_row(rejected)[3]!=first["evidence_sha256"]):
                        raise PermissionError("Rejected observation changed")
                    if cognition.model_revision(catalog,guardian,rejected["model_identity"])!=(
                            rejected["model_revision"],rejected["model_profile_sha256"]):
                        raise PermissionError("Reviewed model changed before retry")
                check_first()
                retry_link={"observation_id":first["id"],"evidence_sha256":first["evidence_sha256"],
                            "reason":reason,"goal_sha256":patch.digest(retry_goal.encode("utf-8")),
                            "source_receipt_sha256":receipt,"integration_allowed":False}
                if "experience_reuse" in rejected:
                    retry_link["experience_reuse"]=rejected["experience_reuse"]
                if "target_sha256" in rejected:
                    retry_link["target_sha256"]=rejected["target_sha256"]
                if confirm({"operation":"retry-rejected-exact-edit","evidence":retry_link,
                            "goal":retry_goal,"remaining_attempts":1}) is not True:
                    raise PermissionError("Exact-edit retry declined")
                check_first()
                cycle.publish(directory,"retry-started.json",retry_link)
                def confirm_retry(title,evidence):
                    check_first()
                    if title=="Autorizar contexto de experiência aprovado":
                        if (diagnostic_retry_check is not None
                                or evidence.get("reuse")!=retry_link.get("experience_reuse")
                                or evidence.get("target_sha256")!=retry_link.get("target_sha256")):
                            raise PermissionError("Approved experience changed before retry")
                    approved=confirm({"operation":"observation","title":title,"evidence":evidence})
                    check_first()
                    return approved
                learned=await learning.observe(root,guardian,catalog,source=source,receipt=receipt,
                    paths=paths,goal=retry_goal,name=name,digest=model_digest,
                    confirm=confirm_retry,infer=infer,experience_ids=experience_ids,indexed=indexed,target_line=target_line)
                check_first()
                second=learned["observation"]
                if any(second.get(k)!=rejected.get(k) for k in (
                        "model_identity","model_revision","model_profile_sha256",
                        "source_receipt_sha256","experience_reuse")) or second.get("target_sha256")!=rejected.get("target_sha256"):
                    raise PermissionError("Retry scope differs")
                retry_link={**retry_link,"second_observation_id":learned["learning"]["id"],
                    "second_evidence_sha256":learned["learning"]["evidence_sha256"],
                    "second_outcome":second["outcome"]}
                cycle.publish(directory,"retry-result.json",retry_link)
        if learned["proposal"] is None:
            raise ValueError("Model rejected; pending observation retained")
        proposal=learned["proposal"]
        changes=verified_changes(proposal,before,receipt,check)
        if admit_changes is not None:
            admit_changes(before,changes)
            check()
        evidence={"operation":"materialize-candidate","base_sha":base,
                  "proposal_sha256":proposal["proposal_sha256"],"patch":proposal["patch"],
                  "patch_sha256":proposal["patch_sha256"],"integration_allowed":False}
        if confirm(evidence) is not True:
            raise PermissionError("Explicit candidate confirmation required")
        check()
        if diagnostic_retry_check is not None:
            diagnostic_retry_check()
            if retry_link is not None:
                check_first()
        # One-shot approval for exact proposal and base, not for execution.
        action="developer.cognitive.candidate"
        scope=base+":"+proposal["proposal_sha256"]
        token=guardian.approve(action,scope)
        guardian.require(action,scope=scope,approval=token)
        epoch=guardian.epoch
        with workspace_lock(root/"source-imports"):
            files,_=patch.snapshot(root/"source-imports"/source,receipt,check)
            if files!=before:
                raise PermissionError("Reviewed source changed")
            head=commit_changes(repo,base,{p:before[p] for p in changes},changes,check,
                                ref="candidate",message="Supervised cognitive candidate",
                                publication=lambda:guardian.authorized_publication(epoch,("developer.execute",)))
        check()
        result={"base_sha":base,"head_sha":head,"proposal_sha256":proposal["proposal_sha256"],
                "patch_sha256":proposal["patch_sha256"],"learning_id":learned["learning"]["id"],
                "source_receipt_sha256":receipt,"integration_allowed":False}
        if "experience_reuse" in proposal:
            result["experience_reuse"]=proposal["experience_reuse"]
        if "target_sha256" in proposal:
            result["target_sha256"]=proposal["target_sha256"]
        if retry_link is not None:
            result["retry"]=retry_link
        with guardian.authorized_publication(epoch,("developer.execute",)):
            check()
            cycle.publish(directory,"candidate.json",result)
        check()
        return result


def seed_fixture(repo, trusted_sha, check):
    original=read_blob(repo,trusted_sha,FIXTURE_PATH)
    if original.count(FIXTURE_OLD)!=1 or FIXTURE_BAD in original:
        raise ValueError("Controlled fixture no longer matches trusted source")
    return commit_changes(repo,trusted_sha,{FIXTURE_PATH:original},
        {FIXTURE_PATH:original.replace(FIXTURE_OLD,FIXTURE_BAD)},check,
        ref="seed",message="Controlled reaction-removal regression")


def validate_fixture(root,guardian,repo,directory,reports,trusted_sha,manifest,
                     seed,candidate,*,confirm,on_unit=None):
    """Require the seeded regression to fail at npm test before validating its fix."""
    from nexus.developer_access import managed_operation
    if oid(git(repo,"rev-parse",candidate+"^{tree}")) != oid(git(repo,"rev-parse",trusted_sha+"^{tree}")):
        raise PermissionError("Fixture correction must restore the exact trusted tree")
    cycle.validate_chain(repo,trusted_sha,[seed,candidate])
    with managed_operation(root,guardian) as check:
        def execute(head):
            outcome=cycle.execute_validation(repo,trusted_sha,head,reports,guardian,check,
                    trusted_sha=trusted_sha,manifest=manifest,on_unit=on_unit)
            if head==seed:
                report,sha=cycle.read_report(reports/("report-"+outcome["service_unit"].removesuffix(".service")+".json"))
                if (sha!=outcome["report_sha256"] or outcome["state"]!="check_failed"
                        or not report["results"] or report["results"][-1]["argv"]!=["npm","test"]):
                    raise ValueError("Seeded regression was not isolated to frontend tests")
            return outcome
        return cycle.run_cycle(directory,trusted_sha,[seed,candidate],
            trusted_sha=trusted_sha,manifest_sha=cycle.digest(cycle.canonical(manifest)),
            confirm=confirm,execute=execute,check=check)


FIXTURE_TEST = "adds, replaces and removes only the reaction for the selected message"
FIXTURE_TEST_FILE = "apps/desktop/src/chatReactions.test.ts"


def journal_tail(unit):
    """Read only the exact supervised unit; never execute output as instructions."""
    if not isinstance(unit,str) or not cycle.UNIT.fullmatch(unit):
        raise ValueError("Invalid diagnostic unit")
    result=subprocess.run(["/usr/bin/journalctl","--user-unit",unit,"--no-pager",
                           "--output=cat","--lines=250"],env={"PATH":"/usr/bin:/bin",
                           "LC_ALL":"C"},stdin=subprocess.DEVNULL,capture_output=True,
                           check=True,timeout=30)
    if not 0<len(result.stdout)<=262144:
        raise ValueError("Diagnostic journal exceeds bounded scope")
    return result.stdout


def fixture_diagnosis(report,outcome,raw):
    """Extract only fixed identifiers from a bounded, untrusted diagnostic."""
    if (outcome.get("state")!="check_failed" or outcome.get("failed_check")!="frontend"
            or outcome.get("exit_code")!=1 or report.get("state")!="blocked"
            or report.get("head_sha")!=outcome.get("head_sha")
            or report.get("service_unit")!=outcome.get("service_unit")
            or not report.get("results")
            or report["results"][-1]!={"name":"frontend","argv":["npm","test"],"exit_code":1}
            or not isinstance(raw,bytes) or not 0<len(raw)<=262144):
        raise ValueError("Not an admitted frontend test failure")
    clean=re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]","",raw.decode("utf-8","strict"))
    failure=re.compile(r"\s*FAIL\s+(?:apps/desktop/)?src/chatReactions\.test\.ts\s*>\s*"
                       +re.escape(FIXTURE_TEST)+r"\s*")
    # Require the actual Vitest failure, not merely a matching filename in a
    # stack trace or model text. Refuse other or multiple reported failures.
    lines=clean.splitlines()
    matches=[line for line in lines if re.match(r"\s*FAIL\s+",line)]
    if len(matches)!=1 or not failure.fullmatch(matches[0]):
        raise ValueError("Expected unique chat reaction test failure absent")
    # The candidate frontend suite contains 209 tests; acceptance verifies the count.
    # Update this reviewed count when the frontend suite changes. Fail closed on
    # partial runs, skipped tests, or conflicting/duplicate summaries.
    summaries=[line for line in lines if re.match(r"\s*Tests\s+",line)]
    if len(summaries)!=1 or not re.fullmatch(
            r"\s*Tests\s+1 failed\s*\|\s*208 passed\s*\(209\)\s*",summaries[0]):
        raise ValueError("Unexpected frontend failure summary")
    return {"version":1,"kind":"frontend-test-failure","head_sha":outcome["head_sha"],
            "report_sha256":outcome["report_sha256"],"service_unit":outcome["service_unit"],
            "journal_sha256":cycle.digest(raw),"test_file":FIXTURE_TEST_FILE,
            "test_name":FIXTURE_TEST,"failed_check":"frontend","exit_code":1,
            "integration_allowed":False}


def diagnosis_goal(diagnosis):
    if (diagnosis.get("test_file")!=FIXTURE_TEST_FILE or diagnosis.get("test_name")!=FIXTURE_TEST
            or diagnosis.get("kind")!="frontend-test-failure"):
        raise ValueError("Unknown diagnostic scope")
    return FIXTURE_GOAL + " Failing frontend test: " + diagnosis["test_name"] + "."


def admit_fixture_correction(before,changes,original):
    """Independent exact-byte oracle for the controlled regression only."""
    if (set(before)!={FIXTURE_PATH} or set(changes)!={FIXTURE_PATH}
            or original.count(FIXTURE_OLD)!=1 or FIXTURE_BAD in original
            or before[FIXTURE_PATH]!=original.replace(FIXTURE_OLD,FIXTURE_BAD)
            or changes[FIXTURE_PATH]!=original):
        raise PermissionError("Diagnostic correction does not restore the controlled source")


def validate_diagnostic_fixture(root,guardian,catalog,repo,directory,reports,trusted_sha,
                                manifest,seed,name,model_digest,*,confirm,infer=None,
                                on_unit=None):
    """Baseline first, one diagnosed repair, one separately approved validation."""
    from nexus.developer_access import managed_operation
    cycle.validate_chain(repo,trusted_sha,[seed])
    if (git(repo,"rev-list","--parents","-n","1",seed).split()!=[seed.encode(),trusted_sha.encode()]
            or git(repo,"diff-tree","--no-commit-id","--name-only","-r","-z",
                   trusted_sha,seed)!=FIXTURE_PATH.encode()+b"\0"):
        raise PermissionError("Unexpected controlled baseline")
    original=read_blob(repo,trusted_sha,FIXTURE_PATH)
    if (original.count(FIXTURE_OLD)!=1 or FIXTURE_BAD in original
            or read_blob(repo,seed,FIXTURE_PATH)!=original.replace(FIXTURE_OLD,FIXTURE_BAD)):
        raise PermissionError("Baseline differs from controlled defect")
    prepared=None
    with managed_operation(root,guardian) as check:
        def execute(head):
            return cycle.execute_validation(repo,trusted_sha,head,reports,guardian,check,
                trusted_sha=trusted_sha,manifest=manifest,on_unit=on_unit)
        def repair(outcome):
            nonlocal prepared
            check()
            if cycle.protected_manifest(trusted_sha)!=manifest:
                raise PermissionError("Trusted controller changed")
            unit=outcome["service_unit"]
            if not cycle.UNIT.fullmatch(unit):
                raise ValueError("Invalid diagnostic unit")
            report_path=reports/("report-"+unit.removesuffix(".service")+".json")
            report,sha=cycle.read_report(report_path)
            if sha!=outcome["report_sha256"] or outcome["head_sha"]!=seed:
                raise PermissionError("Baseline report changed")
            diagnosis=fixture_diagnosis(report,outcome,journal_tail(unit))
            goal=diagnosis_goal(diagnosis)
            check()
            cycle.publish(directory,"diagnosis.json",diagnosis)
            if confirm({"operation":"diagnosis-guided-inference","diagnosis":diagnosis,
                        "goal":goal,"integration_allowed":False}) is not True:
                raise PermissionError("Explicit diagnostic inference confirmation required")
            check()
            def recheck_diagnosis():
                check()
                if (cycle.protected_manifest(trusted_sha)!=manifest
                        or cycle.read_report(report_path)!=(report,sha)
                        or cycle.read_report(directory/"diagnosis.json")[0]!=diagnosis
                        or read_blob(repo,trusted_sha,FIXTURE_PATH)!=original
                        or read_blob(repo,seed,FIXTURE_PATH)!=original.replace(FIXTURE_OLD,FIXTURE_BAD)):
                    raise PermissionError("Baseline diagnostic evidence changed")
            def admit(before,changes):
                recheck_diagnosis()
                admit_fixture_correction(before,changes,original)
            recheck_diagnosis()
            prepared=asyncio.run(prepare(root,guardian,catalog,repo,seed,[FIXTURE_PATH],
                goal,name,model_digest,directory,confirm=confirm,infer=infer,
                admit_changes=admit,diagnostic_retry_check=recheck_diagnosis))
            recheck_diagnosis()
            head=prepared["head_sha"]
            cycle.validate_chain(repo,trusted_sha,[seed,head])
            if (git(repo,"rev-list","--parents","-n","1",head).split()!=[head.encode(),seed.encode()]
                    or oid(git(repo,"rev-parse",head+"^{tree}"))!=oid(git(repo,"rev-parse",trusted_sha+"^{tree}"))):
                raise PermissionError("Diagnostic correction must restore exact trusted tree")
            check()
            linkage={"diagnosis_sha256":cycle.digest(cycle.canonical(diagnosis)),
                "failed_report_sha256":sha,"head_sha":head,
                "proposal_sha256":prepared["proposal_sha256"],
                "goal_sha256":cycle.digest(goal.encode("utf-8")),"integration_allowed":False}
            cycle.publish(directory,"diagnosis-repair.json",linkage)
            print("LIVE DIAGNOSTIC REPAIR PREPARED",cycle.canonical(linkage).decode("ascii"),flush=True)
            return head
        result=cycle.run_cycle(directory,trusted_sha,[seed],trusted_sha=trusted_sha,
            manifest_sha=cycle.digest(cycle.canonical(manifest)),confirm=confirm,
            execute=execute,check=check,repair=repair)
    if prepared is None or result["state"]!="candidate_validated":
        raise ValueError("Diagnostic repair not validated")
    return prepared,result


def record_functional(root,guardian,repo,directory,reports,trusted_sha,manifest,
                      prepared,result,*,confirm):
    """Recheck same-run immutable evidence and publish a pending functional lesson."""
    from contextlib import closing
    import sqlite3
    from nexus import developer_functional_learning as functional
    from nexus import developer_learning as learning
    from nexus.developer_access import managed_operation, READ_ACTION
    with managed_operation(root,guardian,action=READ_ACTION) as check:
        def verify():
            check()
            if cycle.protected_manifest(trusted_sha)!=manifest:
                raise PermissionError("Trusted controller changed")
            cycle.private(directory)
            cycle.private(reports)
            stored,_=cycle.read_report(directory/"result.json")
            candidate,_=cycle.read_report(directory/"candidate.json")
            stored_manifest,_=cycle.read_report(directory/"controller-manifest.json")
            if stored!=result or candidate!=prepared or stored_manifest!=manifest:
                raise PermissionError("Cycle evidence changed")
            manifest_sha=cycle.digest(cycle.canonical(manifest))
            if (result["trusted_sha"]!=trusted_sha or result["base_sha"]!=trusted_sha
                    or result["controller_sha256"]!=manifest_sha
                    or result["cycle_id"]!=directory.name
                    or result["state"]!="candidate_validated"
                    or result["integration_allowed"] is not False
                    or result["network_allowed"] is not False
                    or len(result["attempts"])!=2
                    or prepared["integration_allowed"] is not False):
                raise ValueError("Incomplete functional cycle")
            first,second=result["attempts"]
            base,head=prepared["base_sha"],prepared["head_sha"]
            if (result["candidates"]!=[base,head] or first["head_sha"]!=base
                    or second["head_sha"]!=head or first["state"]!="check_failed"
                    or first["failed_check"]!="frontend" or second["state"]!="validated"):
                raise ValueError("Unexpected functional attempts")
            if result.get("repair_after_failure") is True:
                diagnosis,diagnosis_sha=cycle.read_report(directory/"diagnosis.json")
                linkage,_=cycle.read_report(directory/"diagnosis-repair.json")
                repair_record,_=cycle.read_report(directory/"repair-result.json")
                if (diagnosis.get("head_sha")!=base
                        or diagnosis.get("report_sha256")!=first["report_sha256"]
                        or diagnosis.get("service_unit")!=first["service_unit"]
                        or diagnosis.get("integration_allowed") is not False
                        or linkage!={"diagnosis_sha256":diagnosis_sha,
                            "failed_report_sha256":first["report_sha256"],"head_sha":head,
                            "proposal_sha256":prepared["proposal_sha256"],
                            "goal_sha256":cycle.digest(diagnosis_goal(diagnosis).encode("utf-8")),
                            "integration_allowed":False}
                        or repair_record!={"base_sha":base,"head_sha":head,
                            "failed_report_sha256":first["report_sha256"],"integration_allowed":False}):
                    raise PermissionError("Diagnostic repair linkage changed")
            cycle.validate_chain(repo,trusted_sha,[base,head])
            if (git(repo,"rev-list","--parents","-n","1",base).split()!=[base.encode(),trusted_sha.encode()]
                    or git(repo,"rev-list","--parents","-n","1",head).split()!=[head.encode(),base.encode()]
                    or oid(git(repo,"rev-parse",head+"^{tree}"))!=oid(git(repo,"rev-parse",trusted_sha+"^{tree}"))):
                raise PermissionError("Controlled tree restoration not established")
            paths=git(repo,"diff-tree","--no-commit-id","--name-only","-r","-z",
                      "--no-renames",base,head).rstrip(b"\0").decode("ascii").split("\0")
            if paths!=[FIXTURE_PATH]:
                raise PermissionError("Unexpected controlled fixture change")
            planner,integrity=cycle.load("validation-plan"),cycle.load("release_integrity")
            checks=[{"name":name,"argv":list(argv)} for name,_,argv in planner.CHECKS]
            for index,attempt in enumerate((first,second),1):
                record,_=cycle.read_report(directory/f"attempt-{index}-result.json")
                if record!=attempt or attempt["attempt"]!=index or attempt["base_sha"]!=trusted_sha or attempt["controller_sha256"]!=manifest_sha:
                    raise PermissionError("Attempt evidence changed")
                unit=attempt["service_unit"]
                if not cycle.UNIT.fullmatch(unit):
                    raise ValueError("Invalid unit")
                report,sha=cycle.read_report(reports/("report-"+unit.removesuffix(".service")+".json"))
                if sha!=attempt["report_sha256"]:
                    raise PermissionError("Validation report changed")
                outcome=cycle.classify(report,base=trusted_sha,head=attempt["head_sha"],unit=unit,
                    executor_sha=manifest["scripts/local-ci/validate-candidate.py"],checks=checks,
                    exit_code=attempt.get("exit_code",0),
                    verify_artifact=lambda artifact:integrity.verify_release(
                        reports/"artifacts"/artifact["name"],artifact["sha256"]))
                if any(attempt.get(k)!=v for k,v in outcome.items()):
                    raise PermissionError("Validation outcome changed")
                if index==1 and report["results"][-1]["argv"]!=["npm","test"]:
                    raise ValueError("Expected frontend test failure")
            with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=ro",uri=True)) as db:
                row=db.execute("SELECT id,kind,content,source,confidence FROM learning_proposals WHERE id=?",
                               (prepared["learning_id"],)).fetchone()
                if row is None:
                    raise ValueError("Missing textual observation")
                observed=learning.verify_stored_observation(*row)
            evidence={"version":1,"task":"coding","outcome":"later_candidate_validated",
                "functional_validation":True,"causality_proven":False,"integration_allowed":False,
                "network_allowed":False,"trusted_sha":trusted_sha,"base_sha":base,"head_sha":head,
                "controller_sha256":manifest_sha,"failed_report_sha256":first["report_sha256"],
                "validated_report_sha256":second["report_sha256"],"failed_unit":first["service_unit"],
                "validated_unit":second["service_unit"],"failed_check":"frontend",
                "artifact_sha256":second["artifact"]["sha256"],"proposal_sha256":prepared["proposal_sha256"],
                "patch_sha256":prepared["patch_sha256"],"source_receipt_sha256":prepared["source_receipt_sha256"],
                "observation_id":prepared["learning_id"],"model_identity":observed["model_identity"],
                "model_profile_sha256":observed["model_profile_sha256"],"paths":paths}
            check()
            return evidence
        evidence=verify()
        def recheck():
            if verify()!=evidence:
                raise PermissionError("Functional evidence changed")
        return functional.publish_verified(root,guardian,evidence,confirm=confirm,recheck=recheck)


def run_directory(state):
    state=cycle.private(Path(state).absolute())
    cycle.private(state/"offline-bundle")
    reports=state/"development-reports"
    reports.mkdir(mode=0o700,exist_ok=True)
    cycle.private(reports)
    parent=state/"development-cycles"
    parent.mkdir(mode=0o700,exist_ok=True)
    cycle.private(parent)
    directory=parent/("cycle-"+uuid4().hex)
    directory.mkdir(mode=0o700)
    return directory,reports


def confirm(document):
    print(cycle.canonical(document).decode("ascii"),flush=True)
    return input("Digite YES para autorizar esta etapa: ")=="YES"


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--trusted-sha",required=True)
    parser.add_argument("--state",type=Path,required=True)
    parser.add_argument("--model",required=True)
    parser.add_argument("--digest",required=True)
    parser.add_argument("--goal",required=True)
    parser.add_argument("--paths",nargs="+",required=True)
    args=parser.parse_args(argv)
    try:
        if os.getuid()==0 or not sys.stdin.isatty() or not sys.stdout.isatty() or not sys.flags.isolated:
            raise PermissionError("Normal-user isolated interactive Python required (-I -B)")
        os.umask(0o077)
        manifest=cycle.protected_manifest(args.trusted_sha)
        if oid(git(ROOT,"rev-parse","HEAD"))!=args.trusted_sha:
            raise PermissionError("Trusted checkout must be at exact base")
        sys.path.insert(0,str(ROOT/"apps/backend"))
        from nexus import developer_learning, developer_cognition
        from nexus.developer_import import IMPORT_ACTION
        from nexus.developer_access import managed_operation
        from nexus.developer_task_controller import open_managed_controller
        from nexus.guardian import Policy
        from nexus.guardian_storage import open_guardian
        from nexus.local_update_guardian import ACTION
        from nexus.model_router import ModelCatalog
        developer_cognition.scope("candidate","0"*64,args.paths,args.goal,args.model,args.digest)
        actions={IMPORT_ACTION,developer_learning.ACTION,"developer.cognitive.candidate",ACTION}
        root,controller=open_managed_controller(actions)
        guardian=open_guardian(controller.path.parent,Policy(
            allowed=frozenset({"developer.execute","developer.read","learning.read","learning.write",
                               *developer_cognition.PERMISSIONS}),
            approval_required=frozenset(actions)))
        directory,reports=run_directory(args.state)
        print("Cycle:",directory,flush=True)
        cycle.publish(directory,"controller-manifest.json",manifest)
        if not confirm({"operation":"copy-trusted-local-git","base_sha":args.trusted_sha,
                        "paths":args.paths,"integration_allowed":False}):
            raise PermissionError("Operator declined local Git copy")
        with managed_operation(root,guardian) as check:
            check()
            repo=initialize_repo(ROOT,directory/"candidate.git",args.trusted_sha)
            check()
            catalog=ModelCatalog(root/"nexus.db")
            candidate=asyncio.run(prepare(root,guardian,catalog,repo,args.trusted_sha,
                       args.paths,args.goal,args.model,args.digest,directory,confirm=confirm))
            if cycle.protected_manifest(args.trusted_sha)!=manifest:
                raise PermissionError("Trusted controller changed")
            def execute(head):
                return cycle.execute_validation(repo,args.trusted_sha,head,reports,guardian,check,
                    trusted_sha=args.trusted_sha,manifest=manifest,
                    on_unit=lambda unit:print("UNIT:",unit,flush=True))
            result=cycle.run_cycle(directory,args.trusted_sha,[candidate["head_sha"]],
                trusted_sha=args.trusted_sha,manifest_sha=cycle.digest(cycle.canonical(manifest)),
                confirm=confirm,execute=execute,check=check)
        print(cycle.canonical(result).decode("ascii"))
        return 0 if result["state"]=="candidate_validated" else 1
    except Exception as error:
        print(cycle.canonical({"state":"blocked","error_type":type(error).__name__,
                               "error":str(error)[:512],"integration_allowed":False}).decode("ascii"),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
