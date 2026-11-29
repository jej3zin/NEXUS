import hashlib
import sqlite3
from contextlib import nullcontext
from uuid import uuid4
import pytest
from nexus.cognition_logic import abstract, diagnostics
from nexus.cognition_store import CognitionStore, planner_context


class Guardian:
    def __init__(self):
        self.lock=nullcontext()
        self.denied=set()

    def require(self,action):
        if action in self.denied:
            raise PermissionError(action)


class Sources:
    def __init__(self,rows):
        self.rows=rows

    def get(self,ident):
        return self.rows.get(ident)


def inference(properties,relations=None):
    return abstract(["animal","bird","sparrow"],
                    relations if relations is not None else [{"child":"bird","parent":"animal"},{"child":"sparrow","parent":"bird"}],
                    properties,"sparrow","feathers")


def test_abstract_transitivity():
    value=inference([{"concept":"bird","property":"feathers","value":True}])
    assert value["value"] is True and value["ancestors"]==["animal","bird"]
    assert value["verified"] is False


def test_conflicting_and_missing_properties():
    rows=[{"concept":"bird","property":"feathers","value":True},{"concept":"sparrow","property":"feathers","value":False}]
    assert inference(rows)["reason"]=="conflicting_properties"
    assert inference([])["reason"]=="insufficient_evidence"


def test_cycle_and_unknown_property():
    with pytest.raises(ValueError):
        inference([], [{"child":"bird","parent":"sparrow"},{"child":"sparrow","parent":"bird"}])
    with pytest.raises(ValueError):
        inference([{"concept":"unknown","property":"feathers","value":True}])


def test_diagnostics_and_small_sample():
    assert diagnostics([])["status"]=="abstain"
    rows=[{"probability":0.8,"outcome":True}]*16+[{"probability":0.8,"outcome":False}]*4
    result=diagnostics(rows)
    assert result["brier"]==pytest.approx(0.16)
    assert result["ece"]==pytest.approx(0)
    assert result["calibrated"] is False


@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"nexus.db"
    sqlite3.connect(path).close()
    return CognitionStore(path), Guardian()


def test_case_links_and_stale_source(setup):
    store,g=setup
    lid,rid=str(uuid4()),str(uuid4())
    learning=Sources({lid:{"content":"review","state":"approved"}})
    research=Sources({rid:{"content":"source","digest":hashlib.sha256(b"source").hexdigest()}})
    links=[{"kind":"learning","id":lid},{"kind":"research","id":rid}]
    payload={"prior":0.5,"likelihood_true":0.8,"likelihood_false":0.2,"assumption":"Hypothetical"}
    with pytest.raises(PermissionError):
        store.save(g,learning,research,"estimate",payload,links,"Reviewed",False)
    saved=store.save(g,learning,research,"estimate",payload,links,"Reviewed",True)
    row=CognitionStore(store.path).get(g,learning,research,saved["id"])
    assert row["report"]["posterior"]==pytest.approx(0.8)
    assert planner_context(row)=={"case_id":saved["id"],"method":"estimate","abstained":False,"verified":False,"requires_review":True}
    g.denied.add("research.read")
    with pytest.raises(PermissionError):
        store.get(g,learning,research,saved["id"])
    g.denied.clear()
    research.rows.clear()
    with pytest.raises(ValueError):
        store.get(g,learning,research,saved["id"])
    assert store.delete(g,saved["id"],True)=={"deleted":True}


def test_pending_learning_cannot_link(setup):
    store,g=setup
    lid=str(uuid4())
    learning=Sources({lid:{"state":"pending","content":"pending"}})
    with pytest.raises(ValueError):
        store.save(g,learning,Sources({}),"evidence",{"records":[]},[{"kind":"learning","id":lid}],"Review",True)


def test_forecast_resolution_once_and_cohorts(setup):
    store,g=setup
    for i in range(20):
        value=store.forecast(g,"cohort","Event "+str(i),0.8,"Assumption",True)
        store.resolve(g,value["id"],i<16,"Observed",True)
        with pytest.raises(ValueError):
            store.resolve(g,value["id"],False,"Changed",True)
    pending=store.forecast(g,"cohort","Future",0.5,"Assumption",True)
    assert pending["outcome"] is None
    assert store.scores(g,"cohort")["count"]==20
    assert store.scores(g,"cohort")["unresolved"]==1
    assert store.scores(g,"other")["status"]=="abstain"
    assert len(store.listing(g)["forecasts"])==21


def test_forecast_rejects_unconfirmed_and_invalid(setup):
    store,g=setup
    with pytest.raises(PermissionError):
        store.forecast(g,"cohort","Event",0.5,"Assumption",False)
    with pytest.raises(ValueError):
        store.forecast(g,"cohort","Event",True,"Assumption",True)
    value=store.forecast(g,"cohort","Event",0.5,"Assumption",True)
    with pytest.raises(ValueError):
        store.resolve(g,value["id"],1,"Observed",True)
