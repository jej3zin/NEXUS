"""Observable result checks, not semantic or factual verification."""
from nexus.cognition import key, label
from nexus.cognition_store import canonical, digest, reference


def compare(baseline,candidate,criteria):
    label(baseline,8000)
    label(candidate,8000)
    if not isinstance(criteria,list) or not 1<=len(criteria)<=10:
        raise ValueError("One to ten explicit criteria required")
    seen=set()
    checks=[]
    for row in criteria:
        if not isinstance(row,dict) or set(row)!={"id","literal","required"}:
            raise ValueError("Invalid criterion")
        ident=key(row["id"])
        literal=label(row["literal"],200)
        if ident in seen or type(row["required"]) is not bool:
            raise ValueError("Duplicate or invalid criterion")
        seen.add(ident)
        before=literal in baseline
        after=literal in candidate
        checks.append({"id":ident,"required":row["required"],"baseline":before,"candidate":after})
    return {"checks":checks,"baseline_matches":sum(x["baseline"] for x in checks),
            "candidate_matches":sum(x["candidate"] for x in checks),
            "regressions":[x["id"] for x in checks if x["baseline"] and not x["candidate"]],
            "missing_required":[x["id"] for x in checks if x["required"] and not x["candidate"]],
            "method":"literal_presence","verified":False,"requires_review":True}


def inspect_target(g,agents,projects,kind,ident):
    ident=reference(ident)
    with g.lock:
        g.require("metacognition.review")
        if kind=="agent":
            g.require("agents.read")
            row=agents.get(ident)
            if row is None:
                raise KeyError("Unknown agent")
            issues=[]
            if row["state"]!="completed":
                issues.append("agent_not_completed")
            if not isinstance(row["result"],str) or not row["result"].strip():
                issues.append("missing_result")
            report={"state":row["state"],"issues":issues}
        elif kind=="project":
            row=projects.get(g,ident)
            states={t["key"]:t["state"] for t in row["tasks"]}
            issues=[]
            for task in row["tasks"]:
                if task["state"] in ("failed","interrupted"):
                    issues.append({"task":task["key"],"issue":task["state"]})
                if task["state"] in ("completed","awaiting_review") and task["result"] is None:
                    issues.append({"task":task["key"],"issue":"missing_result"})
                if task["state"] in ("completed","awaiting_review") and any(states.get(d)!="completed" for d in task["definition"]["depends_on"]):
                    issues.append({"task":task["key"],"issue":"unaccepted_dependency"})
            if row["attempts_used"]>=row["plan"]["max_attempts"] and row["state"]!="completed":
                issues.append({"issue":"attempt_budget_exhausted"})
            if row["completed"]!=len(row["tasks"]) and row["state"]=="completed":
                issues.append({"issue":"inconsistent_completion"})
            report={"state":row["state"],"issues":issues,"awaiting_review":sum(t["state"]=="awaiting_review" for t in row["tasks"])}
        else:
            raise ValueError("Unknown target kind")
        return {**report,"kind":kind,"id":ident,"snapshot_digest":digest(canonical(row)),
                "verified":False,"requires_review":True}


def correction_status(g,learning,ident):
    with g.lock:
        g.require("metacognition.review")
        g.require("learning.read")
        row=learning.get(reference(ident))
        if not row or row["kind"]!="correction" or not row["source"].startswith("metacognition:"):
            raise KeyError("Unknown metacognitive correction")
        return {"id":row["id"],"state":row["state"],"reviewed_at":row["reviewed_at"],
                "review_note":row["review_note"],"effectiveness_verified":False}
