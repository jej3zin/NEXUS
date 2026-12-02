import sqlite3
import pytest
from nexus.guardian import Policy, RuntimeGuardian
from nexus.learning import LearningStore
from nexus.metacognition import attention, ReviewSessions, review_case

ACTIONS={"metacognition.review","learning.write","guardian.stop","guardian.resume"}


def entry(ident,priority="normal",required=False,text="Context",claim=None,value=None,source="User"):
    return {"id":ident,"text":text,"priority":priority,"required":required,
            "claim":claim,"value":value,"source":source}


@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"nexus.db"
    sqlite3.connect(path).close()
    guardian=RuntimeGuardian(path,Policy(allowed=frozenset(ACTIONS)))
    learning=LearningStore(path)
    ticks=[0]
    return ReviewSessions(lambda:ticks[0]),guardian,learning,ticks


def test_attention_priority_and_conflicts_even_if_omitted():
    entries=[entry("low","low",text="x"*900,claim="h",value=False,source=None),
             entry("high","high",text="á"*300,claim="h",value=True),
             entry("must","low",True,text="must")]
    selected,report=attention(entries,"low","simple")
    assert [r["id"] for r in selected]==["must","high"]
    assert report["used_bytes"]<=1000
    assert report["omitted"]==["low"] and report["conflicts"]==["h"]
    assert report["missing_sources"]==["low"]


def test_required_overflow_abstains():
    selected,report=attention([entry("must",required=True,text="á"*600)],"low","simple")
    assert selected==[] and report["status"]=="abstain"
    assert report["reason"]=="required_context_exceeds_budget"


@pytest.mark.parametrize("rows",[
    [entry("a"),entry("a")],[entry("a",claim="h",value=1)],
    [entry("a",value=True)],[entry("a",priority="urgent")],
    [entry("a",text="x"*1001)],[entry("a",priority=[])],
])
def test_invalid_context(rows):
    with pytest.raises(ValueError):
        attention(rows,"normal","simple")


def test_replay_flags_mismatch():
    case={"id":"case","method":"estimate","payload":{"prior":0.5,"likelihood_true":0.8,
          "likelihood_false":0.2,"assumption":"Hypothesis"},"report":{}}
    assert review_case(case)["issues"]==["replay_mismatch"]
    case["report"]={"status":"conditional_estimate","posterior":0.8,"calibrated":False,"assumption":"Hypothesis"}
    assert review_case(case)["status"]=="replay_consistent"
    assert review_case(case)["verified"] is False


def test_rounds_and_stale_revision(setup):
    sessions,g,_,_=setup
    rows=[entry("a",claim="h",value=True),entry("b",claim="h",value=False)]
    first=sessions.start(g,rows,"normal","simple","low")
    assert first["risk"]=="medium" and first["max_rounds"]==2
    ident=first["id"]
    with pytest.raises(ValueError):
        sessions.revise(g,ident,[],expected_round=2)
    result=sessions.revise(g,ident,[entry("a")],expected_round=1)
    assert result["round"]==2 and result["attention"]["conflicts"]==[]
    with pytest.raises(ValueError):
        sessions.revise(g,ident,[],expected_round=2)


def test_ttl_absolute_and_revocation(setup):
    sessions,g,_,ticks=setup
    first=sessions.start(g,[],"normal","simple","high")["id"]
    ticks[0]=599
    sessions.get(g,first)
    ticks[0]=600
    with pytest.raises(KeyError):
        sessions.get(g,first)
    second=sessions.start(g,[],"normal","simple","high")["id"]
    g.set_stopped(True)
    with pytest.raises(PermissionError):
        sessions.get(g,second)
    g.set_stopped(False)
    with pytest.raises(KeyError):
        sessions.get(g,second)


def test_correction_once_and_no_context_persistence(setup):
    sessions,g,learning,_=setup
    ident=sessions.start(g,[entry("a",text="private-context")],"normal","simple","high")["id"]
    with pytest.raises(PermissionError):
        sessions.correction(g,learning,ident,"Correct this",False)
    proposal=sessions.correction(g,learning,ident,"Correct this",True)
    assert proposal["state"]=="pending" and proposal["confidence"]==0
    assert "private-context" not in proposal["content"]
    with pytest.raises(ValueError):
        sessions.correction(g,learning,ident,"Again",True)
    assert sessions.discard(g,ident)=={"discarded":True}
    assert len(learning.list())==1


def test_capacity_and_discard(setup):
    sessions,g,_,_=setup
    ids=[sessions.start(g,[],"low","simple","low")["id"] for _ in range(12)]
    with pytest.raises(ValueError):
        sessions.start(g,[],"low","simple","low")
    sessions.discard(g,ids[0])
    sessions.start(g,[],"low","simple","low")
    sessions.clear()
    assert not sessions.sessions


def test_case_scope_and_high_risk(setup):
    sessions,g,_,_=setup
    case={"id":"case","method":"estimate","payload":{"prior":0.5,"likelihood_true":0,"likelihood_false":0,"assumption":"Impossible evidence"},
          "report":{}}
    row=sessions.start(g,[],"low","simple","low",case)
    assert row["risk"]=="high" and "cognition_abstained" in row["review"]["issues"]
    with pytest.raises(ValueError):
        sessions.revise(g,row["id"],[],expected_round=1)
