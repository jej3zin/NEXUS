from contextlib import closing
from datetime import datetime, timezone
import sqlite3
from uuid import uuid4

class AgentTasks:
    def __init__(self, path):
        from nexus.agent_controls import AgentControls
        self.controls = AgentControls(path)
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS agent_tasks (id TEXT PRIMARY KEY, agent TEXT NOT NULL, goal TEXT NOT NULL, state TEXT NOT NULL, result TEXT, created_at TEXT NOT NULL)")
            db.execute("UPDATE agent_tasks SET state='interrupted' WHERE state IN ('running','stopping')")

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
            if db.execute("SELECT count(*) FROM agent_tasks WHERE state IN ('queued','running')").fetchone()[0]>=100:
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

    def require_enabled(self, task):
        item = self.get(task)
        if item is None:
            raise ValueError("Unknown task")
        self.controls.require(item["agent"])

    def transition(self, task, before, after, result=None):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if after in {"running", "completed"}:
                row = db.execute("SELECT agent FROM agent_tasks WHERE id=?", (task,)).fetchone()
                if row is None or not self.controls.enabled(row["agent"], db):
                    raise PermissionError("Agent or area disabled")
            return db.execute("UPDATE agent_tasks SET state=?,result=? WHERE id=? AND state=?",(after,result,task,before)).rowcount==1

    def cancel(self, task):
        with closing(self.connect()) as db, db:
            return db.execute("UPDATE agent_tasks SET state='cancelled' WHERE id=? AND state IN ('queued','running')",(task,)).rowcount==1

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
        if not self.transition(task,"queued","running"):
            raise ValueError("Task not queued")
        try:
            item = self.get(task)
            # Deterministic advisory plans only; no shell, filesystem or network tools.
            self.require_enabled(task)
            result = self.advisory(item["agent"],item["goal"])["result"]
            guardian.require("agents.run")
            self.transition(task,"running","completed",result)
        except Exception:
            self.transition(task,"running","failed")
            raise
        finally:
            self.transition(task,"stopping","interrupted")
        return self.get(task)
