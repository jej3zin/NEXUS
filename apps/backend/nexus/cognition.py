"""Bounded symbolic cognition. User assertions and model assumptions are not verified facts."""
import re
import math
from collections import defaultdict

KEY = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")
MAX_NODES = 24
MAX_EVIDENCE = 40


def label(value, limit=500):
    if not isinstance(value, str) or not value.strip() or len(value)>limit:
        raise ValueError("Invalid text")
    return value


def key(value):
    if not isinstance(value,str) or not KEY.fullmatch(value):
        raise ValueError("Invalid identifier")
    return value


def evidence_report(records):
    if not isinstance(records,list) or len(records)>MAX_EVIDENCE:
        raise ValueError("Evidence limit")
    groups=defaultdict(lambda: {"supports":[],"opposes":[]})
    ids=set()
    for row in records:
        if not isinstance(row,dict) or set(row)!={"id","claim","stance","source","statement"}:
            raise ValueError("Invalid evidence contract")
        ident=key(row["id"])
        claim=key(row["claim"])
        if ident in ids or row["stance"] not in ("supports","opposes"):
            raise ValueError("Duplicate or invalid evidence")
        ids.add(ident)
        label(row["source"],300)
        label(row["statement"],1000)
        groups[claim][row["stance"]].append(ident)
    return [{"claim":claim,**stances,"status":"conflicting" if all(stances.values()) else "asserted",
             "verified":False} for claim,stances in sorted(groups.items())]


def graph_order(nodes):
    if not isinstance(nodes,list) or not 1<=len(nodes)<=MAX_NODES:
        raise ValueError("Graph limit")
    graph={}
    for node in nodes:
        if not isinstance(node,dict) or set(node)!={"id","op","parents","value"}:
            raise ValueError("Invalid node contract")
        name=key(node["id"])
        op=node["op"]
        parents=node["parents"]
        if name in graph or not isinstance(parents,list) or len(parents)>4:
            raise ValueError("Duplicate node or parent limit")
        for parent in parents:
            key(parent)
        if len(set(parents))!=len(parents):
            raise ValueError("Duplicate parent")
        if op=="root":
            if parents or type(node["value"]) is not bool:
                raise ValueError("Root requires explicit boolean assumption")
        elif op=="not":
            if len(parents)!=1 or node["value"] is not None:
                raise ValueError("NOT needs one parent")
        elif op in ("and","or"):
            if not 2<=len(parents)<=4 or node["value"] is not None:
                raise ValueError("AND/OR need two to four parents")
        else:
            raise ValueError("Unsupported structural equation")
        graph[name]=node
    if any(p not in graph for n in nodes for p in n["parents"]):
        raise ValueError("Unknown parent")
    order=[]
    remaining=set(graph)
    while remaining:
        ready=sorted(n for n in remaining if set(graph[n]["parents"])<=set(order))
        if not ready:
            raise ValueError("Causal graph cycle")
        order.extend(ready)
        remaining.difference_update(ready)
    return graph,order


def evaluate(graph,order,interventions):
    values={}
    for name in order:
        node=graph[name]
        if name in interventions:
            values[name]=interventions[name]
            continue
        args=[values[p] for p in node["parents"]]
        op=node["op"]
        values[name]=node["value"] if op=="root" else not args[0] if op=="not" else all(args) if op=="and" else any(args)
    return values


def simulate(nodes,interventions,observations,assumptions):
    graph,order=graph_order(nodes)
    if not isinstance(assumptions,list) or not 1<=len(assumptions)<=10:
        raise ValueError("Explicit assumptions required")
    for text in assumptions:
        label(text)
    for mapping in (interventions,observations):
        if not isinstance(mapping,dict) or len(mapping)>MAX_NODES or any(k not in graph or type(v) is not bool for k,v in mapping.items()):
            raise ValueError("Invalid assignments")
    if not interventions:
        raise ValueError("Intervention required")
    factual=evaluate(graph,order,{})
    conflicts=sorted(k for k,v in observations.items() if factual[k]!=v)
    if conflicts:
        return {"status":"abstain","reason":"model_conflicts_with_observations","conflicts":conflicts,
                "baseline":factual,"counterfactual":None,"assumptions":assumptions,"verified_causality":False}
    alternative=evaluate(graph,order,interventions)
    return {"status":"conditional_simulation","baseline":factual,"counterfactual":alternative,
            "changed":sorted(k for k in graph if factual[k]!=alternative[k]),
            "interventions":interventions,"assumptions":assumptions,"verified_causality":False}


def probability(value):
    if type(value) not in (int,float) or not 0<=value<=1 or not math.isfinite(value):
        raise ValueError("Invalid probability")
    return float(value)


def estimate(prior,likelihood_true,likelihood_false,assumption):
    """Single evidence update. Inputs are elicited assumptions, not learned confidence."""
    label(assumption)
    p,a,b=map(probability,(prior,likelihood_true,likelihood_false))
    numerator=p*a
    denominator=numerator+(1-p)*b
    if denominator<=0:
        return {"status":"abstain","reason":"zero_evidence_probability","posterior":None,
                "calibrated":False,"assumption":assumption}
    return {"status":"conditional_estimate","posterior":numerator/denominator,
            "calibrated":False,"assumption":assumption}
