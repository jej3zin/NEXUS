"""Explicit taxonomy and empirical forecast diagnostics, not verified world knowledge."""
from collections import defaultdict
from nexus.cognition import key, label, probability


def abstract(concepts, relations, properties, subject, property_name):
    if not isinstance(concepts,list) or not 1<=len(concepts)<=40:
        raise ValueError("Concept limit")
    names=set(map(key,concepts))
    if len(names)!=len(concepts) or subject not in names:
        raise ValueError("Unknown or duplicate concept")
    key(property_name)
    if not isinstance(relations,list) or len(relations)>80 or not isinstance(properties,list) or len(properties)>80:
        raise ValueError("Relation limit")
    parents=defaultdict(set)
    for edge in relations:
        if not isinstance(edge,dict) or set(edge)!={"child","parent"}:
            raise ValueError("Invalid relation")
        child,parent=key(edge["child"]),key(edge["parent"])
        if child not in names or parent not in names or parent in parents[child]:
            raise ValueError("Unknown or duplicate relation")
        parents[child].add(parent)
    closure={}
    remaining=set(names)
    while remaining:
        ready=sorted(n for n in remaining if parents[n]<=closure.keys())
        if not ready:
            raise ValueError("Taxonomy cycle")
        for n in ready:
            closure[n]={n}.union(*(closure[p] for p in parents[n]))
        remaining.difference_update(ready)
    support,oppose=set(),set()
    for fact in properties:
        if not isinstance(fact,dict) or set(fact)!={"concept","property","value"}:
            raise ValueError("Invalid property")
        concept,prop=key(fact["concept"]),key(fact["property"])
        if concept not in names or type(fact["value"]) is not bool:
            raise ValueError("Invalid property value")
        if concept in closure[subject] and prop==property_name:
            (support if fact["value"] else oppose).add(concept)
    return {"status":"abstain" if bool(support)==bool(oppose) else "conditional_inference",
            "reason":"conflicting_properties" if support and oppose else "insufficient_evidence" if not support and not oppose else None,
            "value":None if bool(support)==bool(oppose) else bool(support),
            "ancestors":sorted(closure[subject]-{subject}),"supports":sorted(support),
            "opposes":sorted(oppose),"verified":False}


def diagnostics(rows):
    """Fixed five bins; no fit or automatic adjustment of future probabilities."""
    if not isinstance(rows,list) or len(rows)>500:
        raise ValueError("Sample limit")
    bins=[[] for _ in range(5)]
    for row in rows:
        p=probability(row["probability"])
        outcome=row["outcome"]
        if type(outcome) is not bool:
            raise ValueError("Outcome must be boolean")
        bins[min(4,int(p*5))].append((p,int(outcome)))
    n=len(rows)
    if n<20:
        return {"status":"abstain","reason":"fewer_than_20_resolved_forecasts","count":n,
                "brier":None,"ece":None,"bins":[],"calibrated":False}
    summaries=[]
    error=0.0
    brier=0.0
    for i,items in enumerate(bins):
        if not items:
            continue
        mean=sum(p for p,y in items)/len(items)
        actual=sum(y for p,y in items)/len(items)
        error+=len(items)*abs(mean-actual)/n
        brier+=sum((p-y)**2 for p,y in items)/n
        summaries.append({"bin":i,"count":len(items),"mean_probability":mean,"observed_frequency":actual})
    return {"status":"empirical_diagnostics","count":n,"brier":brier,"ece":error,
            "bins":summaries,"calibrated":False,"outcomes_user_asserted":True}
