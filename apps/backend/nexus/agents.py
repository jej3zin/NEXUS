from contextlib import closing, ExitStack
from datetime import datetime, timezone
import sqlite3
import json
from hashlib import sha256
from uuid import uuid4
from nexus.schema_objects import initialize_domain
from nexus.agent_ownership import AgentOwnership
from nexus.agent_usage import specialist_usage, RETENTION
from nexus.agent_budget import BudgetConflict, audit_budget, require_ram

class AgentTasks:
    def __init__(self, path):
        from nexus.agent_controls import AgentControls
        self.controls = AgentControls(path)
        self.path = path
        self._owner = AgentOwnership(path)
        with closing(self.connect()) as db, db:
            initialize_domain(db, "agents")
            initialize_domain(db, "agent_dot_bindings")
            initialize_domain(db, "agent_execution_audit")
            initialize_domain(db, "agent_inference_usage")
            initialize_domain(db, "project_dot_reservations")
            initialize_domain(db, "project_dot_dispatch")
            initialize_domain(db, "specialist_evaluations")
        self.recover_abandoned()

    def close(self):
        """Release outstanding claims only when this executor has shut down."""
        self._owner.close()

    def recover_abandoned(self):
        with self._owner.lock, closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            recovered = self._owner.recover(db)
            if not recovered:
                db.rollback()
            return recovered

    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw",uri=True)
        db.row_factory = sqlite3.Row
        return db

    def submit(self, agent, goal):
        return self._submit(agent, goal)

    def submit_dot(self, agent, goal, binding):
        from nexus.dot_dispatch import validate_binding
        validate_binding(binding)
        if binding["agent"] != agent or binding["goal_sha256"] != sha256(goal.encode("utf-8")).hexdigest():
            raise ValueError("Dot intent mismatch")
        return self._submit(agent, goal, binding)

    def _submit(self, agent, goal, binding=None):
        if agent not in {"planner","archivist","reviewer"} or not goal.strip() or len(goal)>4000:
            raise ValueError("Invalid task")
        self.controls.require(agent)
        task = str(uuid4())
        with self._owner.lock, ExitStack() as pending, closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._owner.recover(db)
            if not self.controls.enabled(agent, db):
                raise PermissionError("Agent or area disabled")
            if db.execute("SELECT count(*) FROM agent_tasks WHERE state IN ('queued','running','stopping','pausing','paused')").fetchone()[0]>=100:
                raise BudgetConflict("queue", "Queue full")
            if binding is not None and self.controls.ticket(agent, db) != binding["agent_revision"]:
                raise PermissionError("Specialist changed")
            reservation = None
            if binding is not None and "project_ref" in binding:
                from nexus.project_dot import require_advisory_capacity, require_intent
                require_intent(db, binding["project_ref"], agent, goal)
                # Admission and the binding that spends it share the writer transaction.
                reservation = require_advisory_capacity(
                    db, binding["project_ref"], self.controls.profile(agent, db)["profile"])
            db.execute("INSERT INTO agent_tasks VALUES (?,?,?,'queued',NULL,?)",(task,agent,goal,datetime.now(timezone.utc).isoformat()))
            if binding is not None:
                # Protect the interval between confirmed enqueue and inference.
                pending.enter_context(self._owner.claim(task))
                intent = json.dumps(binding,sort_keys=True,separators=(",",":"))
                db.execute("INSERT INTO agent_dot_bindings VALUES (?,?,?)",
                           (task,binding["review_id"],intent))
                if reservation:
                    db.execute("""INSERT INTO project_dot_reservations
                                  (task_id,project_id,wall_us,tokens,status) VALUES (?,?,?,?,'held')""",
                               (task, binding["project_ref"]["project_id"], *reservation))
                    db.execute("""INSERT INTO project_dot_dispatch
                                  (task_id,binding_sha256,phase,changed_at)
                                  VALUES (?,?,'pending',strftime('%Y-%m-%dT%H:%M:%f+00:00','now'))""",
                               (task, sha256(intent.encode()).hexdigest()))
        return self.get(task)

    @staticmethod
    def _present(row):
        item = dict(row)
        raw = item.pop("dot_intent", None)
        if raw is not None:
            binding = json.loads(raw)
            item["dot"] = {key: binding[key] for key in ("provider","model","skill","goal_sha256")}
            if "project_ref" in binding:
                item["dot"]["project_ref"] = binding["project_ref"]
        return item

    @staticmethod
    def _query():
        return "SELECT agent_tasks.*, (SELECT intent FROM agent_dot_bindings WHERE task_id=agent_tasks.id) AS dot_intent FROM agent_tasks"

    def dot_binding(self, task):
        with closing(self.connect()) as db:
            row = db.execute("SELECT intent FROM agent_dot_bindings WHERE task_id=?", (task,)).fetchone()
            return json.loads(row["intent"]) if row is not None else None

    def get(self, task):
        with closing(self.connect()) as db:
            row = db.execute(self._query()+" WHERE id=?",(task,)).fetchone()
            return self._present(row) if row else None

    def list(self):
        with closing(self.connect()) as db:
            return [self._present(row) for row in db.execute(self._query()+" ORDER BY created_at DESC,id LIMIT 100")]

    def activity(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id,agent,state,created_at FROM agent_tasks WHERE state IN ('running','stopping','pausing','paused','queued') ORDER BY created_at DESC,id LIMIT 100")]

    def history(self, agent):
        from nexus.agent_controls import CATALOG
        if not any(agent in entries for entries in CATALOG.values()):
            raise ValueError("Unknown specialist")
        with closing(self.connect()) as db:
            return [self._present(row) for row in db.execute(
                self._query()+" WHERE agent=? ORDER BY created_at DESC,id LIMIT 30", (agent,))]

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
                    "usage":specialist_usage(db, agent), "usage_retention_limit":RETENTION,
                    "model_improvement_verified":False}

    def pause(self, task):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return db.execute("UPDATE agent_tasks SET state=CASE WHEN state='queued' THEN 'paused' ELSE 'pausing' END WHERE id=? AND state IN ('queued','running') AND id NOT IN (SELECT task_id FROM agent_dot_bindings)", (task,)).rowcount == 1

    def resume(self, task):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT agent FROM agent_tasks WHERE id=? AND state='paused' AND id NOT IN (SELECT task_id FROM agent_dot_bindings)", (task,)).fetchone()
            if row is None or not self.controls.enabled(row["agent"], db):
                return False
            return db.execute("UPDATE agent_tasks SET state='queued',result=NULL WHERE id=? AND state='paused'", (task,)).rowcount == 1

    def require_enabled(self, task):
        item = self.get(task)
        if item is None:
            raise ValueError("Unknown task")
        self.controls.require(item["agent"])

    def transition(self, task, before, after, result=None, *, expected_ticket=None, dot_review=None):
        with self._owner.lock:
            with ExitStack() as pending, closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT agent,goal,state FROM agent_tasks WHERE id=?", (task,)).fetchone()
                if row is None or row["state"] != before:
                    if row is not None and row["state"] in {"cancelled", "interrupted"}:
                        self._owner.release(task)
                    return False
                bound = db.execute("SELECT review_id,intent FROM agent_dot_bindings WHERE task_id=?", (task,)).fetchone()
                if after in {"running", "completed"}:
                    if (bound is None and dot_review is not None) or (bound is not None and bound["review_id"] != dot_review):
                        raise PermissionError("Exact Dot dispatch required")
                    if not self.controls.enabled(row["agent"], db):
                        raise PermissionError("Agent or area disabled")
                    if expected_ticket is not None and self.controls.ticket(row["agent"], db)!=expected_ticket:
                        raise PermissionError("Specialist profile changed")
                    if bound is not None:
                        binding = json.loads(bound["intent"])
                        if "project_ref" in binding:
                            from nexus.project_dot import require_intent
                            require_intent(db, binding["project_ref"], row["agent"], row["goal"])
                if before == "queued" and after == "running" and bound is None:
                    pending.enter_context(self._owner.claim(task))
                elif not self._owner.owns(task):
                    return False
                if db.execute("UPDATE agent_tasks SET state=?,result=? WHERE id=? AND state=?",
                              (after,result,task,before)).rowcount != 1:
                    raise ValueError("Specialist task changed")
            if after != "running":
                self._owner.release(task)
            return True

    def finish_execution(self, task):
        # Only called by the executor after its work has stopped. If SQLite
        # rejected a final write, a peer must still be able to reconcile it.
        with self._owner.lock:
            try:
                self.transition(task, "stopping", "interrupted")
                self.transition(task, "pausing", "paused")
            finally:
                self._owner.release(task)

    def cancel(self, task):
        with self._owner.lock:
            with closing(self.connect()) as db, db:
                changed = db.execute("UPDATE agent_tasks SET state='cancelled' WHERE id=? AND state IN ('queued','running','paused','pausing','stopping')",(task,)).rowcount==1
            self._owner.release(task)
            return changed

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
        if self.dot_binding(task) is not None:
            raise PermissionError("Dot cannot use generic execution")
        observed=self.controls.profile(item["agent"])
        ticket=self.controls.ticket(item["agent"])
        if ticket!=observed["revision"]:
            raise PermissionError("Profile changed")
        with audit_budget(guardian, "run"):
            require_ram(snapshot(self.path.parent), observed["profile"]["minimum_available_ram_mib"])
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
            self.finish_execution(task)
        return self.get(task)
