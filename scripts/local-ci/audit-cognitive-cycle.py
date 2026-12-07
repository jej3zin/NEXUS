#!/usr/bin/env python3
"""Read-only consolidation audit of a completed v100 A+B+C+D local cycle.

Use a separately reviewed audit checkout and external digests from the accepted
terminal record. No inference, candidate execution, database writes or merge.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location("development_cycle",HERE/"development-cycle.py")
cycle=importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)


def require(condition,message):
    if not condition:
        raise PermissionError(message)


def anchored(path,expected):
    require(isinstance(expected,str) and cycle.DIGEST.fullmatch(expected),"Invalid external digest")
    doc,actual=cycle.read_report(path)
    require(actual==expected,"External evidence digest differs: "+path.name)
    return doc


def restoration(repo,trusted,base,head,defective,reference):
    bridge=cycle.load("cognitive-cycle")
    require(all(isinstance(s,str) and cycle.SHA.fullmatch(s) for s in (trusted,base,head))
            and len({trusted,base,head})==3,"Invalid restoration identities")
    cycle.private(repo)
    require(cycle.git(repo,"rev-list","--parents","-n","1",base).split()==[base.encode(),trusted.encode()]
            and cycle.git(repo,"rev-list","--parents","-n","1",head).split()==[head.encode(),base.encode()],
            "Restoration parent chain differs")
    require(cycle.git(repo,"rev-parse",head+"^{tree}")==cycle.git(repo,"rev-parse",trusted+"^{tree}"),
            "Restored tree differs")
    changed=cycle.git(repo,"diff-tree","--no-commit-id","--name-only","-r","-z","--no-renames",trusted,base)
    require(changed==(bridge.FIXTURE_PATH+"\0").encode(),"Unexpected seed scope")
    require(bridge.read_blob(repo,trusted,bridge.FIXTURE_PATH)==reference
            and bridge.read_blob(repo,base,bridge.FIXTURE_PATH)==defective,"Controlled seed bytes differ")


def evaluation_chain(directory,*,expected_plan,expected_report,trusted,reference,reuse):
    from nexus import developer_evaluation as evaluation, developer_cognition as cognition
    cycle.private(directory)
    plan=anchored(directory/"evaluation-plan.json",expected_plan)
    report=anchored(directory/"evaluation-result.json",expected_report)
    rows=[cycle.read_report(directory/f"evaluation-trial-{i}.json")[0] for i in range(1,9)]
    require(evaluation.verify_completed(plan,rows,report),"Paired evaluation chain differs")
    require(plan["trusted_sha"]==trusted and plan["reference_sha256"]==cycle.digest(reference)
            and plan["contract"]=="developer-target-line-v1"
            and plan["suite"]=="reaction-removal-targeted-v1"
            and plan["target_provided"] is True and plan["integration_allowed"] is False
            and plan["network_allowed"] is False and plan["experience_reuse"]==reuse["experience_reuse"],
            "Evaluation plan scope differs")
    # Reconstruct the planned prompt bytes, not the model answers.
    from nexus.developer_functional_learning import REACTION_ADVISORY, validate_reuse_receipt
    validate_reuse_receipt(plan["experience_reuse"])
    advisory={"entries":[{"advisory":REACTION_ADVISORY}]}
    expected=[]
    for i,(label,source,line) in enumerate(evaluation.cases(reference)):
        target=cognition.reviewed_target({evaluation.PATH:source},[evaluation.PATH],line)
        for arm in (evaluation.ARMS if i%2==0 else evaluation.ARMS[::-1]):
            prompt=cognition.prompt_for({"paths":[evaluation.PATH],"goal":evaluation.GOAL},
                {evaluation.PATH:source},plan["context_tokens"],plan["output_tokens"],
                target_line=line,experience_context=advisory if arm==evaluation.ARMS[1] else None)
            expected.append({"case":label,"arm":arm,"target":target,
                             "prompt_sha256":cycle.digest(prompt.encode()),"prompt_bytes":len(prompt.encode())})
    require(plan["trials"]==expected,"Reconstructed paired prompt plan differs")
    return report


def audit(state,cycle_id,*,trusted,controller_sha,failed_sha,validated_sha,diagnosis_sha,
          plan_sha,evaluation_sha,reuse_head,manifest):
    from nexus import developer_evaluation as evaluation, developer_cognition as cognition
    bridge=cycle.load("cognitive-cycle")
    require(isinstance(cycle_id,str) and re.fullmatch(r"cycle-[0-9a-f]{32}",cycle_id),"Invalid cycle ID")
    state=cycle.private(Path(state).absolute())
    directory=cycle.private(cycle.private(state/"development-cycles")/cycle_id)
    reports=cycle.private(state/"development-reports")
    stored_manifest=anchored(directory/"controller-manifest.json",controller_sha)
    require(stored_manifest==manifest,"Controller differs from accepted historical cycle")
    result,_=cycle.read_report(directory/"result.json")
    initial,_=cycle.read_report(directory/"cycle.json")
    candidate,_=cycle.read_report(directory/"candidate.json")
    require(result["state"]=="candidate_validated" and result["cycle_id"]==cycle_id
            and result["trusted_sha"]==result["base_sha"]==trusted
            and result["controller_sha256"]==controller_sha
            and result["integration_allowed"] is False and result["network_allowed"] is False
            and result["repair_after_failure"] is True and len(result["attempts"])==2,
            "Incomplete diagnostic cycle")
    first,second=result["attempts"]
    base,head=first["head_sha"],second["head_sha"]
    require(result["candidates"]==[base,head] and initial["candidates"]==[base]
            and all(initial[k]==result[k] for k in initial if k!="candidates")
            and candidate["base_sha"]==base and candidate["head_sha"]==head
            and candidate["integration_allowed"] is False
            and first["state"]=="check_failed" and first["failed_check"]=="frontend"
            and second["state"]=="validated" and second["previous_attempt"]==base,
            "Cycle attempts differ")
    repo=directory/"candidate.git"
    reference=bridge.read_blob(ROOT,trusted,bridge.FIXTURE_PATH)
    require(reference.count(bridge.FIXTURE_OLD)==1 and bridge.FIXTURE_BAD not in reference,
            "Historical reference differs")
    restoration(repo,trusted,base,head,reference.replace(bridge.FIXTURE_OLD,bridge.FIXTURE_BAD),reference)
    planner=cycle.load("validation-plan")
    integrity=cycle.load("release_integrity")
    checks=[{"name":name,"argv":list(argv)} for name,_,argv in planner.CHECKS]
    for i,(attempt,external) in enumerate(((first,failed_sha),(second,validated_sha)),1):
        stored,_=cycle.read_report(directory/f"attempt-{i}-result.json")
        require(stored==attempt and attempt["attempt"]==i and attempt["base_sha"]==trusted
                and attempt["controller_sha256"]==controller_sha and attempt["report_sha256"]==external,
                "Attempt record differs")
        unit=attempt["service_unit"]
        require(cycle.UNIT.fullmatch(unit),"Invalid validation unit")
        doc=anchored(reports/("report-"+unit.removesuffix(".service")+".json"),external)
        classified=cycle.classify(doc,base=trusted,head=attempt["head_sha"],unit=unit,
            executor_sha=manifest["scripts/local-ci/validate-candidate.py"],checks=checks,
            exit_code=attempt.get("exit_code",0),
            verify_artifact=lambda a:integrity.verify_release(reports/"artifacts"/a["name"],a["sha256"]))
        require(all(attempt.get(k)==v for k,v in classified.items()),"Historical classification differs")
        if i==1:
            require(doc["results"][-1]["argv"]==["npm","test"],"Not the intended frontend failure")
    diagnosis=anchored(directory/"diagnosis.json",diagnosis_sha)
    linkage,_=cycle.read_report(directory/"diagnosis-repair.json")
    repair,_=cycle.read_report(directory/"repair-result.json")
    require(diagnosis["head_sha"]==base and diagnosis["report_sha256"]==failed_sha
            and diagnosis["service_unit"]==first["service_unit"]
            and diagnosis["integration_allowed"] is False
            and linkage=={"diagnosis_sha256":diagnosis_sha,"failed_report_sha256":failed_sha,
                         "head_sha":head,"proposal_sha256":candidate["proposal_sha256"],
                         "goal_sha256":cycle.digest(bridge.diagnosis_goal(diagnosis).encode()),
                         "integration_allowed":False}
            and repair=={"base_sha":base,"head_sha":head,"failed_report_sha256":failed_sha,
                         "integration_allowed":False},"Diagnosis linkage differs")
    reuse_dir=cycle.private(directory/"experience-reuse")
    reuse,_=cycle.read_report(reuse_dir/"candidate.json")
    require(reuse["head_sha"]==reuse_head and reuse["integration_allowed"] is False,
            "Reused candidate differs")
    variant=b'if (reaction === undefined) delete next["user"];'
    require(variant not in reference,"Unexpected reuse reference")
    defective=reference.replace(bridge.FIXTURE_OLD,variant)
    restoration(reuse_dir/"candidate.git",trusted,reuse["base_sha"],reuse_head,defective,reference)
    line=[i for i,value in enumerate(cognition.patch.text_lines(defective),1)
          if value.lstrip(" \t").encode()==variant]
    require(len(line)==1,"Reuse target ambiguous")
    target=cognition.reviewed_target({evaluation.PATH:defective},[evaluation.PATH],line[0])
    require(reuse["target_sha256"]==cycle.digest(cognition.canonical(target)),"Reuse target differs")
    evaluation_report=evaluation_chain(directory/"cognitive-evaluation",expected_plan=plan_sha,
        expected_report=evaluation_sha,trusted=trusted,reference=reference,reuse=reuse)
    return {"version":1,"state":"historical_evidence_verified","cycle_id":cycle_id,
            "historical_sha":trusted,"controller_sha256":controller_sha,
            "validated_head":head,"validated_report_sha256":validated_sha,
            "artifact_sha256":second["artifact"]["sha256"],"reuse_head":reuse_head,
            "evaluation_plan_sha256":plan_sha,"evaluation_report_sha256":evaluation_sha,
            "evaluation_summary":evaluation_report["summary"],
            "evaluation_trials":[{key:row[key] for key in
                ("case","arm","outcome","elapsed_ms","output_bytes","resources")}
                for row in evaluation_report["trials"]],
            "historical_artifact_rehashed":True,"both_trees_restored":True,
            "memory_database_reverified":False,"model_outputs_reexecuted":False,
            "current_release_homologated":False,"automatic_promotion":False,
            "network_allowed":False,"integration_allowed":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--state",type=Path,required=True)
    parser.add_argument("--cycle-id",required=True)
    parser.add_argument("--audit-sha",required=True)
    parser.add_argument("--trusted",required=True)
    for arg in ("controller-sha","failed-sha","validated-sha","diagnosis-sha","plan-sha","evaluation-sha","reuse-head"):
        parser.add_argument("--"+arg,required=True)
    args=vars(parser.parse_args(argv))
    try:
        require(os.getuid()!=0 and sys.flags.isolated and sys.dont_write_bytecode,
                "Normal user, isolated Python -I -B required")
        current=args.pop("audit_sha")
        trusted=args["trusted"]
        require(cycle.SHA.fullmatch(current) and cycle.SHA.fullmatch(trusted)
                and cycle.git(ROOT,"rev-parse","HEAD").decode().strip()==current,
                "Exact audit checkout required")
        require(Path(__file__).read_bytes()==cycle.git(ROOT,"show",current+":scripts/local-ci/audit-cognitive-cycle.py"),
                "Audit entry point differs")
        cycle.git(ROOT,"merge-base","--is-ancestor",trusted,current)
        manifest=cycle.protected_manifest(current)
        for path,value in manifest.items():
            require(cycle.digest(cycle.git(ROOT,"show",trusted+":"+path))==value,
                    "Protected historical code differs: "+path)
        sys.path.insert(0,str(ROOT/"apps/backend"))
        report=audit(**args,manifest=manifest)
        require(cycle.protected_manifest(current)==manifest,"Audit controller changed")
        print("V100 HISTORICAL AUDIT PASS",cycle.canonical(report).decode("ascii"),flush=True)
        return 0
    except Exception as error:
        print(cycle.canonical({"state":"blocked","error_type":type(error).__name__,
                               "error":str(error)[:512],"integration_allowed":False}).decode("ascii"),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
