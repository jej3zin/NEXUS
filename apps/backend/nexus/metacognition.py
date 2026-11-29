"""Bounded functional self-review, not introspection or verification of truth."""
from copy import deepcopy
from time import monotonic
from uuid import uuid4
from nexus.cognition import key, label
from nexus.cognition_store import canonical, compute

BUDGETS={"low":1000,"normal":2500,"high":5000}
COMPLEXITY={"simple":0,"complex":2000}
ROUNDS={"low":1,"medium":2,"high":3}
MAX_SESSIONS=12
TTL=600


def attention(entries,priority,complexity):
    if not isinstance(priority,str) or not isinstance(complexity,str) or priority not in BUDGETS or complexity not in COMPLEXITY:
        raise ValueError("Invalid attention settings")
    if not isinstance(entries,list) or len(entries)>30:
        raise ValueError("Context limit")
    budget=BUDGETS[priority]+COMPLEXITY[complexity]
    seen=set()
    checked=[]
    claims={}
    missing=[]
    for row in entries:
        if not isinstance(row,dict) or set(row)!={"id","text","priority","required","claim","value","source"}:
            raise ValueError("Invalid context entry")
        ident=key(row["id"])
        if ident in seen or not isinstance(row["priority"],str) or row["priority"] not in BUDGETS or type(row["required"]) is not bool:
            raise ValueError("Invalid or duplicate entry")
        seen.add(ident)
        label(row["text"],1000)
        if row["source"] is not None:
            label(row["source"],300)
        else:
            missing.append(ident)
        if row["claim"] is not None:
            claim=key(row["claim"])
            if type(row["value"]) is not bool:
                raise ValueError("Claim requires boolean stance")
            claims.setdefault(claim,set()).add(row["value"])
        elif row["value"] is not None:
            raise ValueError("Stance requires claim")
        checked.append((row,len(canonical(row).encode("utf-8"))))
    required=sum(size for row,size in checked if row["required"])
    conflicts=sorted(claim for claim,values in claims.items() if len(values)>1)
    if required>budget:
        return [],{"status":"abstain","reason":"required_context_exceeds_budget","budget_bytes":budget,
                   "used_bytes":0,"omitted":sorted(seen),"conflicts":conflicts,"missing_sources":sorted(missing)}
    selected=[]
    used=0
    for row,size in sorted(checked,key=lambda pair:(not pair[0]["required"],-BUDGETS[pair[0]["priority"]],pair[0]["id"])):
        if used+size<=budget:
            selected.append(deepcopy(row))
            used+=size
    return selected,{"status":"selected","budget_bytes":budget,"used_bytes":used,
                     "omitted":sorted(seen-{row["id"] for row in selected}),
                     "conflicts":conflicts,"missing_sources":sorted(missing)}


def review_case(case):
    if case is None:
        return {"status":"not_requested","issues":[]}
    result=compute(case["method"],case["payload"])
    issues=[]
    if canonical(result)!=canonical(case["report"]):
        issues.append("replay_mismatch")
    if case["method"]=="evidence":
        if any(row["status"]=="conflicting" for row in result):
            issues.append("conflicting_evidence")
        if not result:
            issues.append("insufficient_evidence")
    elif result["status"]=="abstain":
        issues.append("cognition_abstained")
    return {"status":"review_required" if issues else "replay_consistent",
            "issues":issues,"case_id":case["id"],"verified":False}


class ReviewSessions:
    def __init__(self,clock=monotonic):
        self.clock=clock
        self.sessions={}

    def purge(self,g):
        # Caller holds Guardian lock; TTL is absolute, not extended on access.
        expired=[ident for ident,row in self.sessions.items()
                 if row["epoch"]!=g.epoch or self.clock()>=row["expires"]]
        for ident in expired:
            del self.sessions[ident]

    def clear(self):
        self.sessions.clear()

    def _require(self,g,action):
        self.purge(g)
        g.require(action)

    def _get(self,ident):
        if ident not in self.sessions:
            raise KeyError("Unknown or expired session")
        return self.sessions[ident]

    @staticmethod
    def view(ident,row):
        return {"id":ident,"round":row["round"],"max_rounds":ROUNDS[row["risk"]],
                "risk":row["risk"],"context":deepcopy(row["context"]),
                "attention":deepcopy(row["attention"]),"review":deepcopy(row["review"]),
                "correction_id":row["correction_id"],"verified":False}

    def start(self,g,entries,priority,complexity,risk,case=None):
        if not isinstance(risk,str) or risk not in ROUNDS:
            raise ValueError("Invalid risk")
        with g.lock:
            self._require(g,"metacognition.review")
            if len(self.sessions)>=MAX_SESSIONS:
                raise ValueError("Session capacity")
            selected,report=attention(entries,priority,complexity)
            review=review_case(case)
            if risk=="low" and (report["conflicts"] or report["status"]=="abstain" or review["issues"]):
                risk="medium"
            if review["issues"] or report["status"]=="abstain":
                risk="high"
            ident=str(uuid4())
            row={"epoch":g.epoch,"expires":self.clock()+TTL,"round":1,"risk":risk,
                 "priority":priority,"complexity":complexity,"context":selected,
                 "attention":report,"review":review,"correction_id":None}
            self.sessions[ident]=row
            return self.view(ident,row)

    def revise(self,g,ident,entries,case=None,expected_round=None):
        with g.lock:
            self._require(g,"metacognition.review")
            row=self._get(ident)
            if type(expected_round) is not int or expected_round!=row["round"]:
                raise ValueError("Stale review round")
            if row["round"]>=ROUNDS[row["risk"]] or row["correction_id"]:
                raise ValueError("Review budget exhausted or correction submitted")
            if row["review"].get("case_id")!=(case["id"] if case else None):
                raise ValueError("Case scope cannot change")
            selected,report=attention(entries,row["priority"],row["complexity"])
            review=review_case(case)
            row.update(context=selected,attention=report,review=review,round=row["round"]+1)
            # Risk may increase but the absolute cap never exceeds three total rounds.
            if review["issues"] or report["status"]=="abstain":
                row["risk"]="high"
            return self.view(ident,row)

    def case_id(self,g,ident):
        with g.lock:
            self._require(g,"metacognition.review")
            return self._get(ident)["review"].get("case_id")

    def get(self,g,ident):
        with g.lock:
            self._require(g,"metacognition.review")
            return self.view(ident,self._get(ident))

    def discard(self,g,ident):
        with g.lock:
            self._require(g,"metacognition.review")
            self._get(ident)
            del self.sessions[ident]
            return {"discarded":True}

    def correction(self,g,learning,ident,note,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit correction required")
        label(note,1000)
        with g.lock:
            self._require(g,"metacognition.review")
            g.require("learning.write")
            row=self._get(ident)
            if row["correction_id"]:
                raise ValueError("Correction already submitted")
            # Only explicit user note and fixed diagnostics, never context text.
            content=("Correção proposta pelo usuário; revisão obrigatória.\n"+note+
                     "\nRodada: "+str(row["round"])+"; conflitos: "+str(len(row["attention"]["conflicts"]))+
                     "; itens omitidos: "+str(len(row["attention"]["omitted"]))+
                     "; diagnóstico: "+row["review"]["status"])
            proposal=learning.propose("correction",content,"metacognition:"+ident,0.0)
            row["correction_id"]=proposal["id"]
            return proposal
