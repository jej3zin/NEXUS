import pytest
from nexus.cognition import evidence_report, simulate, estimate, graph_order


def root(name,value):
    return {"id":name,"op":"root","parents":[],"value":value}


def node(name,op,parents):
    return {"id":name,"op":op,"parents":parents,"value":None}


def test_conditional_intervention():
    graph=[root("rain",True),root("sprinkler",False),node("wet","or",["rain","sprinkler"])]
    result=simulate(graph,{"rain":False},{"wet":True},["Assume wetness has only these two causes"])
    assert result["baseline"]["wet"] is True
    assert result["counterfactual"]["wet"] is False
    assert result["changed"]==["rain","wet"]
    assert result["verified_causality"] is False


def test_intervention_replaces_equation():
    graph=[root("power",True),node("dark","not",["power"]),node("alarm","and",["dark","power"])]
    result=simulate(graph,{"dark":True},{},["Hypothetical equations"])
    assert result["counterfactual"]["power"] is True
    assert result["counterfactual"]["alarm"] is True


def test_abstain_on_conflicting_observation():
    result=simulate([root("a",True)],{"a":False},{"a":False},["Assumption"])
    assert result["status"]=="abstain"
    assert result["counterfactual"] is None


@pytest.mark.parametrize("graph",[
    [],[root("a",True),root("a",False)],
    [node("a","not",["a"])],
    [node("a","not",["b"]),node("b","not",["a"])],
    [node("a","not",["missing"])],
    [root("a",1)],
    [root("a",True),node("b","exec",["a"])],
    [root("a",True),node("b","or",["a","a"])],
])
def test_invalid_graph(graph):
    with pytest.raises(ValueError):
        graph_order(graph)


@pytest.mark.parametrize("interventions,observations,assumptions",[
    ({},{},["a"]),({"missing":True},{},["a"]),
    ({"a":1},{},["a"]),({"a":False},{"a":"false"},["a"]),
    ({"a":False},{},[]),
])
def test_invalid_simulation(interventions,observations,assumptions):
    with pytest.raises(ValueError):
        simulate([root("a",True)],interventions,observations,assumptions)


def test_evidence_conflict_preserves_provenance():
    rows=[{"id":"e1","claim":"h1","stance":"supports","source":"note one","statement":"claim"},
          {"id":"e2","claim":"h1","stance":"opposes","source":"note two","statement":"counterclaim"}]
    assert evidence_report(rows)==[{"claim":"h1","supports":["e1"],"opposes":["e2"],"status":"conflicting","verified":False}]
    with pytest.raises(ValueError):
        evidence_report(rows+[rows[0]])


def test_conditional_bayes():
    result=estimate(0.2,0.8,0.1,"Assumed conditional likelihoods")
    assert result["posterior"]==pytest.approx(2/3)
    assert result["calibrated"] is False
    assert estimate(0.5,0,0,"Impossible evidence")["status"]=="abstain"


@pytest.mark.parametrize("p",[-0.1,1.1,float("nan"),float("inf"),True])
def test_invalid_probability(p):
    with pytest.raises(ValueError):
        estimate(p,0.8,0.1,"Assumption")
