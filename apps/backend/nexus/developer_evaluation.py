"""Paired, read-only evaluation of approved Developer experience.

The fixed suite is deliberately narrow: four controlled variants of reaction
removal in a reviewed source snapshot. No model output is executed, no memory
is written, and no score can promote a model or grant permissions.
"""
from statistics import median
import math
from pathlib import Path

from nexus import developer_cognition as cognition
from nexus import developer_functional_learning as functional
from nexus.developer_access import managed_operation, READ_ACTION
from nexus.agent_controls import AgentControls
from nexus.developer_patch import digest, text_lines

PATH="apps/desktop/src/chatReactions.ts"
REFERENCE='if (reaction === undefined) delete next[side];'
GOAL=("Fix the supplied target in setReaction so an undefined reaction removes "
      "only the selected message side, preserving the other side. "
      "Change only the defective target line.")
VARIANTS=(
    ("fixed-user",'if (reaction === undefined) delete next["user"];'),
    ("fixed-assistant",'if (reaction === undefined) delete next["assistant"];'),
    ("opposite-side",'if (reaction === undefined) delete next[side === "user" ? "assistant" : "user"];'),
    ("fixed-property",'if (reaction === undefined) delete next.user;'),
)
ARMS=("without_experience","with_experience")


def cases(reviewed):
    lines=text_lines(reviewed)
    positions=[i for i,line in enumerate(lines) if line.lstrip(" \t")==REFERENCE]
    if len(positions)!=1:
        raise ValueError("Evaluation reference missing or ambiguous")
    index=positions[0]
    original=lines[index]
    indent=original[:len(original)-len(REFERENCE)]
    result=[]
    for label,body in VARIANTS:
        if any(line.lstrip(" \t")==body for line in lines):
            raise ValueError("Evaluation defect already present")
        source=("\n".join(lines[:index]+[indent+body]+lines[index+1:])+"\n").encode()
        result.append((label,source,index+1))
    return result


def resource_samples(result):
    """Only bounded numeric host snapshots. Not per-model peak usage."""
    raw=result.get("system_resources")
    if not isinstance(raw,dict):
        raw={}
    def ram(key):
        r=raw.get(key)
        if isinstance(r,dict):
            total,available=r.get("total"),r.get("available")
            if type(total) is int and type(available) is int and 0<=available<=total<=2**63-1:
                return {"total_bytes":total,"available_bytes":available}
        return None
    def gpu(key):
        rows=raw.get(key)
        if not isinstance(rows,list) or not 1<=len(rows)<=16:
            return None
        used,total=0,0
        for row in rows:
            if not isinstance(row,dict):
                return None
            t,u=row.get("total_mib"),row.get("used_mib")
            if type(t) is not int or type(u) is not int or not 0<=u<=t<=2**31-1:
                return None
            used+=u
            total+=t
        return {"total_mib":total,"used_mib":used}
    return {"ram_before":ram("ram_before"),"ram_after":ram("ram_after"),
            "gpu_before":gpu("gpu_before"),"gpu_after":gpu("gpu_after"),
            "peak_measured":False,"host_wide":True}


def score(text, source, line, reviewed, check):
    if not isinstance(text,str):
        raise ValueError("Invalid evaluation model output")
    output=text.encode("utf-8")
    try:
        raw,changes,_=cognition.exact_proposal(text,{PATH:source},[PATH],check,target_line=line)
    except ValueError:
        check()
        return {"outcome":"exact_rejected","patch_sha256":None,
                "output_sha256":digest(output),"output_bytes":len(output)}
    return {"outcome":"exact_correct" if changes=={PATH:reviewed} else "semantic_mismatch",
            "patch_sha256":digest(raw),"output_sha256":digest(output),"output_bytes":len(output)}


def summarize(rows):
    expected={(label,arm) for label,_ in VARIANTS for arm in ARMS}
    if len(rows)!=len(expected) or {(r["case"],r["arm"]) for r in rows}!=expected:
        raise ValueError("Incomplete or duplicate paired evaluation")
    arms={}
    for arm in ARMS:
        selected=[r for r in rows if r["arm"]==arm]
        arms[arm]={"trials":len(selected),
                   "exact_correct":sum(r["outcome"]=="exact_correct" for r in selected),
                   "exact_rejected":sum(r["outcome"]=="exact_rejected" for r in selected),
                   "semantic_mismatch":sum(r["outcome"]=="semantic_mismatch" for r in selected),
                   "median_elapsed_ms":median(r["elapsed_ms"] for r in selected),
                   "median_output_bytes":median(r["output_bytes"] for r in selected)}
    indexed={(r["case"],r["arm"]):r for r in rows}
    wins=losses=ties=0
    for label,_ in VARIANTS:
        a=indexed[label,ARMS[0]]["outcome"]=="exact_correct"
        b=indexed[label,ARMS[1]]["outcome"]=="exact_correct"
        wins+=int(b and not a)
        losses+=int(a and not b)
        ties+=int(a==b)
    delta=arms[ARMS[1]]["exact_correct"]-arms[ARMS[0]]["exact_correct"]
    latency_delta=arms[ARMS[1]]["median_elapsed_ms"]-arms[ARMS[0]]["median_elapsed_ms"]
    bytes_delta=arms[ARMS[1]]["median_output_bytes"]-arms[ARMS[0]]["median_output_bytes"]
    return {"arms":arms,"paired_wins":wins,"paired_losses":losses,"paired_ties":ties,
            "median_latency_delta_ms":round(latency_delta,2),
            "median_output_bytes_delta":bytes_delta,
            "accuracy_delta_percentage_points":100*delta/len(VARIANTS),
            "observed_direction":"positive" if delta>0 else "negative" if delta<0 else "tie",
            "causality_proven":False,"generalization_proven":False,
            "automatic_promotion":False,"functional_validation":False}


def verify_completed(plan,rows,report):
    """Cross-check immutable plan/trial/report chain; not a signature or oracle replay."""
    plan_sha=digest(cognition.canonical(plan)+b"\n")
    if (len(plan["trials"])!=8 or len(rows)!=8 or report.get("trials")!=rows
            or report.get("plan_sha256")!=plan_sha
            or any(report.get(k)!=plan[k] for k in
                   ("suite","trusted_sha","model_identity","experience_reuse"))
            or report.get("summary")!=summarize(rows)
            or report.get("target_provided") is not True
            or any(report.get(k) is not False for k in
                   ("integration_allowed","network_allowed","memory_written"))):
        raise ValueError("Evaluation report chain differs")
    for i,(entry,row) in enumerate(zip(plan["trials"],rows),1):
        if (row.get("trial")!=i or row.get("plan_sha256")!=plan_sha
                or any(row.get(k)!=v for k,v in entry.items())
                or row.get("outcome") not in {"exact_correct","exact_rejected","semantic_mismatch"}
                or row.get("integration_allowed") is not False):
            raise ValueError("Evaluation trial differs from plan")
    return True


async def evaluate(root,guardian,catalog,*,reviewed,trusted_sha,model_identity,experience_ids,
                   confirm,emit,infer=None,recheck=lambda:None):
    """One trial per arm per case; no retry, no execution, no model ranking."""
    if (not isinstance(trusted_sha,str) or len(trusted_sha)!=40
            or any(c not in "0123456789abcdef" for c in trusted_sha)):
        raise ValueError("Invalid evaluation release identity")
    suite=cases(reviewed)
    root=Path(root)
    infer=cognition.generate_local if infer is None else infer
    with managed_operation(root,guardian,action=READ_ACTION) as admission:
        permissions=(*cognition.PERMISSIONS,"learning.read","memory.read")
        for action in permissions:
            guardian.require(action)
        name=model_identity.rpartition("@")[0]
        controls=AgentControls(root/"nexus.db",initialize=False)
        profile=controls.profile("developer")["profile"]
        if profile["model"] is not None and profile["model"]!=name:
            raise PermissionError("Evaluation model conflicts with Developer profile")
        revision=cognition.model_revision(catalog,guardian,model_identity)
        keys=functional.reuse_ids(experience_ids)
        def selected():
            return functional.select_reuse(root,guardian,ids=keys,model_identity=model_identity,
                model_profile_sha256=revision[1],paths=[PATH])
        experience=selected()
        receipt=functional.reuse_receipt(experience)
        def check():
            admission()
            for action in permissions:
                guardian.policy.require(action)
        def boundary():
            check()
            recheck()
            if (controls.profile("developer")["profile"]!=profile
                    or cognition.model_revision(catalog,guardian,model_identity)!=revision
                    or selected()!=experience):
                raise PermissionError("Evaluation model, profile or experience changed")
            check()
        context,output=profile["context_tokens"],profile["output_tokens"]
        plan={"version":1,"suite":"reaction-removal-targeted-v1","trusted_sha":trusted_sha,
              "reference_sha256":digest(reviewed),"model_identity":model_identity,
              "model_revision":revision[0],"model_profile_sha256":revision[1],
              "developer_profile_sha256":digest(cognition.canonical(profile)),
              "context_tokens":context,"output_tokens":output,"experience_reuse":receipt,
              "contract":"developer-target-line-v1","trials":[],
              "target_provided":True,"integration_allowed":False,"network_allowed":False}
        prompts=[]
        for index,(label,source,line) in enumerate(suite):
            target=cognition.reviewed_target({PATH:source},[PATH],line)
            for arm in (ARMS if index%2==0 else ARMS[::-1]):
                prompt=cognition.prompt_for({"paths":[PATH],"goal":GOAL},{PATH:source},context,output,
                    target_line=line,experience_context=experience if arm==ARMS[1] else None)
                entry={"case":label,"arm":arm,"target":target,
                       "prompt_sha256":digest(prompt.encode()),"prompt_bytes":len(prompt.encode())}
                plan["trials"].append(entry)
                prompts.append((entry,prompt,source,line))
        plan_sha=digest(cognition.canonical(plan)+b"\n")
        boundary()
        if confirm({"operation":"approve-paired-evaluation","plan":plan,
                    "plan_sha256":plan_sha,"experience":experience}) is not True:
            raise PermissionError("Evaluation declined")
        boundary()
        emit("evaluation-plan.json",plan)
        rows=[]
        for index,(entry,prompt,source,line) in enumerate(prompts,1):
            boundary()
            if confirm({"operation":"evaluate-one-local-inference","trial":index,
                        "plan_sha256":plan_sha,**entry,"integration_allowed":False}) is not True:
                raise PermissionError("Evaluation trial declined")
            boundary()
            result=await cognition.interruptible(infer(guardian,catalog,root,prompt,"coding",context,
                output,"balanced",1,pinned=model_identity,response_contract="developer-target-line-v1"),
                check,profile["timeout_seconds"])
            boundary()
            if not isinstance(result,dict) or result.get("identity")!=model_identity or result.get("provider")!="ollama":
                raise PermissionError("Evaluation inference identity differs")
            elapsed=result.get("elapsed_ms")
            if type(elapsed) not in (int,float) or not math.isfinite(elapsed) or not 0<=elapsed<=180000:
                raise ValueError("Invalid evaluation timing")
            scored=score(result.get("text"),source,line,reviewed,check)
            row={**entry,**scored,"elapsed_ms":elapsed,"resources":resource_samples(result),
                 "trial":index,"plan_sha256":plan_sha,"integration_allowed":False}
            boundary()
            emit(f"evaluation-trial-{index}.json",row)
            rows.append(row)
        report={"version":1,"plan_sha256":plan_sha,"suite":plan["suite"],
                "trusted_sha":trusted_sha,"model_identity":model_identity,
                "experience_reuse":receipt,"trials":rows,"summary":summarize(rows),
                "target_provided":True,"integration_allowed":False,"network_allowed":False,
                "memory_written":False}
        verify_completed(plan,rows,report)
        boundary()
        emit("evaluation-result.json",report)
        return report
