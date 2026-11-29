"""Local explicitly reviewed cases and prospective forecast records."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from uuid import UUID, uuid4

from nexus.cognition import label, key, probability, evidence_report, simulate, estimate
from nexus.cognition_logic import abstract, diagnostics

METHODS={"evidence":evidence_report,"simulate":simulate,"estimate":estimate,"abstract":abstract}


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False)


def reference(value):
    if not isinstance(value,str):
        raise ValueError("Invalid reference")
    return str(UUID(value))


def compute(method,payload):
    if not isinstance(method,str) or method not in METHODS or not isinstance(payload,dict):
        raise ValueError("Invalid case")
    if len(canonical(payload).encode())>100000:
        raise ValueError("Case too large")
    try:
        return METHODS[method](**payload)
    except (TypeError,KeyError) as error:
        raise ValueError("Invalid case payload") from error


class CognitionStore:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS cognition_cases (
                id TEXT PRIMARY KEY, method TEXT NOT NULL, payload TEXT NOT NULL,
                report TEXT NOT NULL, links TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS cognition_forecasts (
                id TEXT PRIMARY KEY, cohort TEXT NOT NULL, event TEXT NOT NULL, probability REAL NOT NULL,
                assumption TEXT NOT NULL, outcome INTEGER, outcome_note TEXT, created_at TEXT NOT NULL,
                resolved_at TEXT)""")

    def connect(self):
        db=sqlite3.connect(self.path.absolute().as_uri()+"?mode=rw",uri=True,timeout=0.5)
        db.row_factory=sqlite3.Row
        return db

    @staticmethod
    def source(g,learning,research,kind,ident):
        g.require("learning.read" if kind=="learning" else "research.read")
        row=(learning if kind=="learning" else research).get(ident)
        if row is None or (kind=="learning" and row["state"]!="approved"):
            raise ValueError("Unavailable or unapproved source")
        sha=digest(row["content"])
        if kind=="research" and row["digest"]!=sha:
            raise ValueError("Evidence digest mismatch")
        return sha

    def save(self,g,learning,research,method,payload,links,note,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit review required")
        label(note,1000)
        if not isinstance(links,list) or not 1<=len(links)<=5:
            raise ValueError("Source links required")
        with g.lock:
            g.require("cognition.write")
            g.require("cognition.analyze")
            report=compute(method,payload)
            checked=[]
            for link in links:
                if not isinstance(link,dict) or set(link)!={"kind","id"} or link["kind"] not in ("learning","research"):
                    raise ValueError("Invalid source link")
                ident=reference(link["id"])
                sha=self.source(g,learning,research,link["kind"],ident)
                item={"kind":link["kind"],"id":ident,"digest":sha}
                if item in checked:
                    raise ValueError("Duplicate source")
                checked.append(item)
            if not any(x["kind"]=="learning" for x in checked):
                raise ValueError("Approved learning reference required")
            ident=str(uuid4())
            with closing(self.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT count(*) FROM cognition_cases").fetchone()[0]>=100:
                    raise ValueError("Case capacity")
                db.execute("INSERT INTO cognition_cases VALUES (?,?,?,?,?,?,?)",
                           (ident,method,canonical(payload),canonical(report),canonical(checked),note,now()))
            return {"id":ident,"report":report,"links":checked,"reviewed":True,"verified":False}

    def get(self,g,learning,research,ident):
        with g.lock:
            g.require("cognition.read")
            with closing(self.connect()) as db:
                row=db.execute("SELECT * FROM cognition_cases WHERE id=?",(reference(ident),)).fetchone()
            if row is None:
                raise KeyError("Unknown case")
            result=dict(row)
            for name in ("payload","report","links"):
                result[name]=json.loads(result[name])
            for link in result["links"]:
                if self.source(g,learning,research,link["kind"],link["id"])!=link["digest"]:
                    raise ValueError("Source changed; review again")
            result["verified"]=False
            return result

    def delete(self,g,ident,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit deletion required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("cognition.write")
            if not db.execute("DELETE FROM cognition_cases WHERE id=?",(reference(ident),)).rowcount:
                raise KeyError("Unknown case")
            return {"deleted":True}

    def forecast(self,g,cohort,event,p,assumption,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit forecast required")
        key(cohort)
        label(event,500)
        label(assumption)
        p=probability(p)
        with g.lock,closing(self.connect()) as db,db:
            g.require("cognition.write")
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM cognition_forecasts").fetchone()[0]>=500:
                raise ValueError("Forecast capacity")
            ident=str(uuid4())
            db.execute("INSERT INTO cognition_forecasts VALUES (?,?,?,?,?,NULL,NULL,?,NULL)",
                       (ident,cohort,event,p,assumption,now()))
            return {"id":ident,"cohort":cohort,"probability":p,"outcome":None,"calibrated":False}

    def resolve(self,g,ident,outcome,note,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit outcome required")
        if type(outcome) is not bool:
            raise ValueError("Boolean outcome required")
        label(note,1000)
        with g.lock,closing(self.connect()) as db,db:
            g.require("cognition.write")
            if not db.execute("UPDATE cognition_forecasts SET outcome=?,outcome_note=?,resolved_at=? WHERE id=? AND outcome IS NULL",
                              (int(outcome),note,now(),reference(ident))).rowcount:
                raise ValueError("Unknown or already resolved forecast")
            return {"id":ident,"outcome":outcome,"user_asserted":True}

    def scores(self,g,cohort):
        key(cohort)
        with g.lock,closing(self.connect()) as db:
            g.require("cognition.read")
            rows=db.execute("SELECT probability,outcome FROM cognition_forecasts WHERE cohort=? AND outcome IS NOT NULL",(cohort,)).fetchall()
            pending=db.execute("SELECT count(*) FROM cognition_forecasts WHERE cohort=? AND outcome IS NULL",(cohort,)).fetchone()[0]
        return {**diagnostics([{"probability":r["probability"],"outcome":bool(r["outcome"])} for r in rows]),"cohort":cohort,"unresolved":pending}

    def listing(self,g):
        with g.lock,closing(self.connect()) as db:
            g.require("cognition.read")
            return {"cases":[dict(r) for r in db.execute("SELECT id,method,created_at FROM cognition_cases ORDER BY created_at DESC,id")],
                    "forecasts":[dict(r) for r in db.execute("SELECT id,cohort,event,probability,outcome,created_at,resolved_at FROM cognition_forecasts ORDER BY created_at DESC,id")]}


def planner_context(case):
    # Fixed diagnostics only, no free text from a case or external source enters the model.
    report=case["report"]
    if case["method"]=="evidence":
        conflict=sum(x["status"]=="conflicting" for x in report)
        return {"case_id":case["id"],"method":"evidence","conflicting_claims":conflict,
                "verified":False,"requires_review":True}
    return {"case_id":case["id"],"method":case["method"],
            "abstained":report["status"]=="abstain","verified":False,"requires_review":True}
