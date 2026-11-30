from contextlib import closing
from datetime import datetime, timezone
import sqlite3
from uuid import uuid4
from nexus.schema_objects import initialize_domain

class AgentTasks:
    def __init__(self, path):
        from nexus.agent_controls import AgentControls
        self.controls = AgentControls(path)
        self.path = path
        with closing(self.connect()) as db, db:
            initialize_domain(db, "agents")
            initialize_domain(db, "agent_execution_audit")
            initialize_domain(db, "specialist_evaluations")
            db.execute("UPDATE agent_tasks SET state='interrupted' WHERE state IN ('running','stopping','pausing')")

    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw",uri=True)
        db.row_factory = sqlite3.Row
        return db

    def submit(self, agent, goal):
        if agent not in {"planner","archivist","reviewer"} or not goal.strip() or len(goal)>4000:
            raise ValueError("Invalid task")
        self.controls.require(agent)
        task = str(uuid4())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not self.controls.enabled(agent, db):
                raise PermissionError("Agent or area disabled")
            if db.execute("SELECT count(*) FROM agent_tasks WHERE state IN ('queued','running','stopping','pausing','paused')").fetchone()[0]>=100:
                raise ValueError("Queue full")
            db.execute("INSERT INTO agent_tasks VALUES (?,?,?,'queued',NULL,?)",(task,agent,goal,datetime.now(timezone.utc).isoformat()))
        return self.get(task)

    def get(self, task):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM agent_tasks WHERE id=?",(task,)).fetchone()
            return dict(row) if row else None

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("SELECT * FROM agent_tasks ORDER BY created_at DESC,id LIMIT 100")]

    def activity(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id,agent,state,created_at FROM agent_tasks WHERE state IN ('running','stopping','pausing','paused','queued') ORDER BY created_at DESC,id LIMIT 100")]

    def history(self, agent):
        from nexus.agent_controls import CATALOG
        if not any(agent in entries for entries in CATALOG.values()):
            raise ValueError("Unknown specialist")
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id,agent,state,created_at,goal,result FROM agent_tasks WHERE agent=? ORDER BY created_at DESC,id LIMIT 30", (agent,))]

    def execution_evidence(self, agent):
        from nexus.agent_controls import CATALOG
        if not any(agent in entries for entries in CATALOG.values()):
            raise ValueError("Unknown specialist")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            counts={row["state"]:row["count"] for row in db.execute(
                "SELECT state,count(*) AS count FROM agent_tasks WHERE agent=? GROUP BY state",(agent,))}
            events=[dict(row) for row in db.execute(
                "SELECT id,task_id,state,timestamp FROM agent_execution_events WHERE agent=? ORDER BY id DESC LIMIT 50",(agent,))]
            return {"states":counts,"events":events,"event_retention_limit":2000,
                    "model_improvement_verified":False}

    def pause(self, task):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return db.execute("UPDATE agent_tasks SET state=CASE WHEN state='queued' THEN 'paused' ELSE 'pausing' END WHERE id=? AND state IN ('queued','running')", (task,)).rowcount == 1

    def resume(self, task):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT agent FROM agent_tasks WHERE id=? AND state='paused'", (task,)).fetchone()
            if row is None or not self.controls.enabled(row["agent"], db):
                return False
            return db.execute("UPDATE agent_tasks SET state='queued',result=NULL WHERE id=? AND state='paused'", (task,)).rowcount == 1

    def require_enabled(self, task):
        item = self.get(task)
        if item is None:
            raise ValueError("Unknown task")
        self.controls.require(item["agent"])

    def transition(self, task, before, after, result=None, *, expected_ticket=None):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if after in {"running", "completed"}:
                row = db.execute("SELECT agent FROM agent_tasks WHERE id=?", (task,)).fetchone()
                if row is None or not self.controls.enabled(row["agent"], db):
                    raise PermissionError("Agent or area disabled")
                if expected_ticket is not None and self.controls.ticket(row["agent"], db)!=expected_ticket:
                    raise PermissionError("Specialist profile changed")
            return db.execute("UPDATE agent_tasks SET state=?,result=? WHERE id=? AND state=?",(after,result,task,before)).rowcount==1

    def cancel(self, task):
        with closing(self.connect()) as db, db:
            return db.execute("UPDATE agent_tasks SET state='cancelled' WHERE id=? AND state IN ('queued','running','paused','pausing','stopping')",(task,)).rowcount==1

    @staticmethod
    def advisory(agent, goal):
        plans = {"planner":"Define requirements; identify dependencies; propose milestones.",
                 "archivist":"Identify relevant records; propose classification; request review.",
                 "reviewer":"Identify assumptions; check evidence; flag risks for review."}
        if agent not in plans or not isinstance(goal,str) or not goal.strip() or len(goal)>4000:
            raise ValueError("Invalid advisory request")
        return {"agent":agent,"result":"Objetivo: " + goal + "\n" + plans[agent]}

    def run(self, task, guardian):
        guardian.require("agents.run")
        from nexus.resources import snapshot
        epoch=guardian.epoch
        item=self.get(task)
        if item is None:
            raise ValueError("Unknown task")
        observed=self.controls.profile(item["agent"])
        ticket=self.controls.ticket(item["agent"])
        if ticket!=observed["revision"]:
            raise PermissionError("Profile changed")
        ram=snapshot(self.path.parent)["ram"]
        if ram is None or ram["available"]<observed["profile"]["minimum_available_ram_mib"]*1024*1024:
            raise PermissionError("Insufficient available RAM for specialist")
        if not self.transition(task,"queued","running",expected_ticket=ticket):
            raise ValueError("Task not queued")
        try:
            item = self.get(task)
            # Deterministic advisory plans only; no shell, filesystem or network tools.
            self.require_enabled(task)
            result = self.advisory(item["agent"],item["goal"])["result"]
            with guardian.lock:
                guardian.require("agents.run")
                if guardian.epoch != epoch:
                    raise PermissionError("Task revoked")
                if not self.transition(task,"running","completed",result,expected_ticket=ticket):
                    raise PermissionError("Task state changed")
        except Exception:
            self.transition(task,"running","failed")
            raise
        finally:
            self.transition(task,"stopping","interrupted")
            self.transition(task,"pausing","paused")
        return self.get(task)
