"""Persistent, explicitly approved project graphs. No background worker or external effects."""
from contextlib import closing
from datetime import datetime, timezone
import json
import hashlib
import hmac
from secrets import token_bytes
import re
import sqlite3
from time import monotonic
from nexus.project_activity import project_activity
from nexus.agent_budget import BudgetConflict, GenerationBusy, audit_budget, audit_refusal, require_ram
from uuid import uuid4

from nexus.schema_objects import initialize_domain

MAX_PROJECTS = 50
MAX_TASKS = 30
KEY = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")


def now():
    return datetime.now(timezone.utc).isoformat()


def bounded(value, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError("Invalid text")
    return value


def validate_graph(tasks):
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_TASKS:
        raise ValueError("Invalid graph size")
    graph = {}
    for task in tasks:
        if not isinstance(task, dict) or set(task) != {"key","title","acceptance","depends_on","kind","arguments"}:
            raise ValueError("Invalid task contract")
        key = task["key"]
        if not isinstance(key,str) or not KEY.fullmatch(key) or key in graph:
            raise ValueError("Invalid or duplicate task key")
        bounded(task["title"], 200)
        bounded(task["acceptance"], 500)
        deps = task["depends_on"]
        if not isinstance(deps,list) or len(deps)>MAX_TASKS or not all(isinstance(d,str) and KEY.fullmatch(d) for d in deps) or len(set(deps))!=len(deps):
            raise ValueError("Invalid dependencies")
        args = task["arguments"]
        if task["kind"] == "manual":
            if args != {}:
                raise ValueError("Manual task takes no arguments")
        elif task["kind"] == "skill":
            from nexus.skills import SLUG, validate_input
            if not isinstance(args,dict) or set(args)!={"slug","version","text"}:
                raise ValueError("Invalid skill arguments")
            if not isinstance(args["slug"],str) or not SLUG.fullmatch(args["slug"]) or type(args["version"]) is not int or not 1<=args["version"]<=100:
                raise ValueError("Invalid skill reference")
            validate_input(args["text"])
        elif task["kind"] == "agent":
            if not isinstance(args,dict) or set(args)!={"role","goal"} or args["role"] not in ("planner","archivist","reviewer"):
                raise ValueError("Invalid agent arguments")
            bounded(args["goal"],2000)
        else:
            raise ValueError("Unsupported task kind")
        graph[key]=deps
    if any(d not in graph for deps in graph.values() for d in deps):
        raise ValueError("Unknown dependency")
    remaining = set(graph)
    ordered = []
    while remaining:
        ready = sorted(k for k in remaining if set(graph[k]).issubset(ordered))
        if not ready:
            raise ValueError("Cyclic dependency")
        ordered.extend(ready)
        remaining.difference_update(ready)
    return ordered


class ProjectStore:
    def __init__(self,path):
        self.path=path
        self.recovery_secret = token_bytes(32)
        with closing(self.connect()) as db,db:
            initialize_domain(db, "projects")
        with project_activity(self.path) as acquired, closing(self.connect()) as db, db:
            if not acquired:
                return
            # A restart never resumes or retries an interrupted claim automatically.
            db.execute("BEGIN IMMEDIATE")
            running = db.execute("SELECT project_id,key FROM strategic_tasks WHERE state='running'").fetchall()
            if not running and not db.execute("SELECT 1 FROM strategic_projects WHERE state='active' LIMIT 1").fetchone():
                # Even an empty IMMEDIATE commit can contend with an audit
                # reader in DELETE mode. Release the reservation without a commit.
                db.rollback()
                return
            for row in running:
                self.event(db,row["project_id"],row["key"],"interrupted")
            db.execute("UPDATE strategic_tasks SET state='interrupted',claim=NULL WHERE state='running'")
            db.execute("UPDATE strategic_projects SET state='paused',updated_at=? WHERE state='active'",(now(),))

    def connect(self):
        db=sqlite3.connect(self.path.absolute().as_uri()+"?mode=rw",uri=True,timeout=0.5)
        db.row_factory=sqlite3.Row
        return db

    @staticmethod
    def event(db,project,key,action):
        db.execute("INSERT INTO strategic_events(project_id,task_key,action,timestamp) VALUES (?,?,?,?)",(project,key,action,now()))
        db.execute("DELETE FROM strategic_events WHERE id <= (SELECT max(id)-2000 FROM strategic_events)")

    @staticmethod
    def project(db,project):
        row=db.execute("SELECT * FROM strategic_projects WHERE id=?",(project,)).fetchone()
        if row is None:
            raise KeyError("Unknown project")
        return dict(row)

    @staticmethod
    def tasks(db,project):
        items=[]
        for row in db.execute("SELECT * FROM strategic_tasks WHERE project_id=? ORDER BY key",(project,)).fetchall():
            item=dict(row)
            item["definition"]=json.loads(item["definition"])
            item.pop("claim")
            item["result"]=json.loads(item["result"]) if item["result"] else None
            items.append(item)
        return items

    @staticmethod
    def ready(item,states):
        return item["state"]=="pending" and all(states.get(dep)=="completed" for dep in item["definition"]["depends_on"])

    @classmethod
    def detail(self,db,project):
        value=self.project(db,project)
        tasks=self.tasks(db,project)
        states={t["key"]:t["state"] for t in tasks}
        for task in tasks:
            task["ready"]=value["state"]=="active" and self.ready(task,states)
        value["control_revision"]=self.control_revision(db,project)
        value["plan"]=self.metadata(db,project)
        value["attempts_used"]=sum(t["attempts"] for t in tasks)
        value["milestones"]=[{"key":key,"completed":states.get(key)=="completed"} for key in value["plan"]["milestones"]]
        value["tasks"]=tasks
        value["completed"]=sum(t["state"]=="completed" for t in tasks)
        value["total"]=len(tasks)
        value["progress_percent"]=round(100*value["completed"]/len(tasks))
        return value

    def list(self,g):
        with g.lock,closing(self.connect()) as db:
            g.require("projects.read")
            return [dict(r) for r in db.execute("SELECT * FROM strategic_projects ORDER BY created_at DESC,id LIMIT ?",(MAX_PROJECTS,))]

    def get(self,g,project):
        with g.lock,closing(self.connect()) as db:
            g.require("projects.read")
            epoch = g.epoch
            db.execute("BEGIN")
            state = self.detail(db, project)
            state["recovery"] = self.recovery_view(state, epoch)
            busy = bool(db.execute("SELECT 1 FROM strategic_tasks WHERE state='running' LIMIT 1").fetchone())
            state["coordination"] = self.coordination_view(state, busy)
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Project read revoked")
            return state

    def coordination_view(self, state, busy):
        """Derive next decisions from the same read transaction as the checkpoint.
        Suggestions are advisory: no admission, permission or execution grant.
        """
        remaining = state["recovery"]["attempts_remaining"]
        completed = set(state["recovery"]["completed"])
        # Rank only runnable entries. Human acceptance is still required before
        # a dependent can run. Equal priorities retain deterministic key order.
        milestones = set(state["plan"]["milestones"]) - completed
        dependencies = {t["key"]: set(t["definition"]["depends_on"]) - completed
                        for t in state["tasks"] if t["state"] == "pending"}
        path = set(milestones)
        todo = list(path)
        while todo:
            for dependency in dependencies.get(todo.pop(), ()):
                if dependency not in path:
                    path.add(dependency)
                    todo.append(dependency)
        suggestions = []
        rows = []
        for task in state["tasks"]:
            definition = task["definition"]
            missing = sorted(set(definition["depends_on"]) - completed)
            kind = definition["kind"]
            role = definition["arguments"]["role"] if kind == "agent" else None
            sources = []
            integrity = "none"
            status = task["state"]
            if role is not None and status in {"awaiting_review", "completed"}:
                execution = task["result"]
                if status == "completed" and isinstance(execution, dict):
                    execution = execution.get("execution")
                try:
                    recorded = self.verified_handoff(state["id"], task, state["tasks"], execution)
                    if recorded:
                        integrity = "digest_match" if "handoff_sha256" in execution else "legacy_match"
                except ValueError:
                    integrity = "invalid"
            if role is not None and status in {"failed", "interrupted"}:
                try:
                    self.checked_agent_inputs(state["id"], task, state["tasks"])
                except ValueError:
                    integrity = "invalid"
            if integrity == "invalid" and status in {"failed", "interrupted"}:
                decision = "invalid_handoff"
            elif status in {"completed", "cancelled", "running"}:
                decision = status
            elif state["state"] != "active":
                decision = "project_inactive"
            elif status == "awaiting_review":
                decision = "invalid_handoff" if integrity == "invalid" else "review_result"
            elif status in {"failed", "interrupted"}:
                decision = "review_retry" if task["key"] in state["recovery"]["retry"] else "blocked"
            elif status != "pending" or missing:
                decision = "dependencies" if status == "pending" else "blocked"
            elif kind == "manual":
                decision = "manual_review"
            elif remaining == 0 or task["attempts"] >= 2:
                decision = "budget"
            elif busy:
                decision = "executor_busy"
            else:
                decision = "review_execution"
                if role is not None:
                    try:
                        sources = [{"task_key": item["task_key"], "agent": item["agent"]}
                                   for item in self.checked_agent_inputs(state["id"], task, state["tasks"])]
                    except ValueError:
                        integrity = "invalid"
                        decision = "invalid_handoff"
                if integrity != "invalid":
                    key = task["key"]
                    unlocks = sum(missing == {key} for missing in dependencies.values())
                    suggestions.append((key not in path, key not in milestones, -unlocks,
                                        task["attempts"], key))
            row = {"key": task["key"], "decision": decision, "missing_dependencies": missing,
                   "specialist": role, "accepted_sources": sources, "handoff_integrity": integrity}
            if decision == "review_execution" and role is not None:
                from nexus.project_dot import proposal
                row["dot_handoff"] = proposal(state, task, sources)
            rows.append(row)
        return {"state_sha256": state["recovery"]["state_sha256"], "tasks": rows,
                "suggested_batch": [entry[-1] for entry in sorted(suggestions)[:min(3, remaining)]],
                "executor_busy": busy,
                "authorization_to_execute": False}

    def recovery_view(self, state, epoch):
        content = checkpoint(state)
        def receipt(action, task=""):
            payload = json.dumps([content, epoch, action, task], separators=(",", ":")).encode()
            return hmac.digest(self.recovery_secret, payload, "sha256").hex()

        available = state["state"] in {"active", "paused"}
        remaining = max(0, state["plan"]["max_attempts"] - state["attempts_used"])
        completed = {task["key"] for task in state["tasks"] if task["state"] == "completed"}
        retries = {}
        for task in state["tasks"]:
            definition = task["definition"]
            if (available and remaining and task["state"] in {"failed", "interrupted"} and task["attempts"] < 2
                    and definition["kind"] in {"skill", "agent"} and completed.issuperset(definition["depends_on"])):
                # This view also backs require_recovery inside the retry transaction.
                if definition["kind"] == "agent":
                    try:
                        self.checked_agent_inputs(state["id"], task, state["tasks"])
                    except ValueError:
                        continue
                retries[task["key"]] = receipt("retry", task["key"])
        return {"state_sha256": content, "attempts_remaining": remaining,
                "completed": sorted(completed), "awaiting_review": [task["key"] for task in state["tasks"]
                    if task["state"] == "awaiting_review"],
                "resume": receipt("resume") if state["state"] == "paused" else None, "retry": retries}

    def require_recovery(self, state, epoch, action, key, expected):
        view = self.recovery_view(state, epoch)
        observed = view["resume"] if action == "resume" else view["retry"].get(key)
        if (not observed or not isinstance(expected, str) or not expected.isascii()
                or not hmac.compare_digest(observed, expected)):
            raise ValueError("Project changed or is not recoverable; read its current checkpoint")

    def collaboration_activity(self,g):
        """Live claims with accepted cross-specialist dependencies, not inferred concurrency."""
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.read")
            epoch = g.epoch
            g.require("agents.read")
            db.execute("BEGIN")
            live=[]
            for row in db.execute("""SELECT t.project_id,t.key,p.objective
                FROM strategic_tasks t JOIN strategic_projects p ON p.id=t.project_id
                WHERE t.state='running' AND t.claim IS NOT NULL AND p.state='active'
                ORDER BY t.project_id,t.key LIMIT 10"""):
                tasks=self.tasks(db,row["project_id"])
                task=next((t for t in tasks if t["key"]==row["key"]),None)
                if not task or task["definition"]["kind"]!="agent":
                    continue
                try:
                    inputs=self.checked_agent_inputs(row["project_id"],task,tasks)
                except ValueError:
                    continue
                if not inputs:
                    continue
                live.append({"project_id":row["project_id"],"objective":row["objective"],
                    "task_key":row["key"],"target":task["definition"]["arguments"]["role"],
                    "sources":[{"agent":s["agent"],"task_key":s["task_key"]} for s in inputs],
                    "state":"running","completed":sum(t["state"]=="completed" for t in tasks),"total":len(tasks)})
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Collaboration read revoked")
            return live

    def collaborations(self,g):
        """A read-only projection of real, recorded cross-specialist handoffs."""
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.read")
            epoch = g.epoch
            g.require("agents.read")
            db.execute("BEGIN")
            rows=[]
            projects=db.execute("SELECT id,objective,state FROM strategic_projects ORDER BY updated_at DESC,id LIMIT 20").fetchall()
            for project in projects:
                tasks=self.tasks(db,project["id"])
                by_key={t["key"]:t for t in tasks}
                for task in tasks:
                    if task["definition"]["kind"]!="agent" or task["state"] not in {"awaiting_review","completed"}:
                        continue
                    execution=task["result"]
                    if task["state"]=="completed" and isinstance(execution,dict):
                        execution=execution.get("execution")
                    if not isinstance(execution,dict):
                        continue
                    try:
                        inputs = self.verified_handoff(project["id"], task, tasks, execution)
                    except ValueError:
                        # Corrupt or stale evidence cannot appear as a verified handoff.
                        continue
                    if not inputs:
                        continue
                    target=task["definition"]["arguments"]["role"]
                    sources=[{"task_key": source["task_key"], "agent": source["agent"],
                              "title": by_key[source["task_key"]]["definition"]["title"]}
                             for source in inputs]
                    rows.append({"project_id":project["id"],"objective":project["objective"],"project_state":project["state"],
                                 "target":target,"task_key":task["key"],"title":task["definition"]["title"],"state":task["state"],
                                 "sources":sources,"completed":sum(t["state"]=="completed" for t in tasks),"total":len(tasks)})
                    if len(rows)>=30:
                        break
                if len(rows)>=30:
                    break
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Collaboration history revoked")
            return rows

    def delegation_evidence(self, g, project):
        from nexus.project_evidence import capture, evidence
        actions = ("projects.read", "agents.read")
        with g.lock:
            epoch = g.epoch
            for action in actions:
                g.require(action)
            # Profiles and ledger belong to the same revision as the raw events.
            # Receipt validation and final authorization do not need a read lock.
            with closing(self.connect()) as db:
                db.execute("BEGIN")
                state = self.detail(db, project)
                snapshot = capture(db, state)
                required_tokens = {}
                if snapshot.needs_token_profiles:
                    from nexus.agent_controls import AgentControls
                    controls = AgentControls(self.path, initialize=False)
                    roles = {t["definition"]["arguments"]["role"] for t in state["tasks"]
                             if t["definition"]["kind"] == "agent"}
                    for role in sorted(roles):
                        profile = controls.profile(role, db)["profile"]
                        required_tokens[role] = profile["context_tokens"] + profile["output_tokens"]
            report = evidence(snapshot)
            budget = report.get("dot_budget")
            if budget and "tokens" in budget:
                budget["required_tokens"] = required_tokens
            # Waiting for the publication lease only needs the verified report.
            # Drop the raw project, private results and unverified candidates now.
            del snapshot, state
            with g.authorized_publication(epoch, actions):
                return report

    def audit(self,g,project):
        with g.lock,closing(self.connect()) as db:
            g.require("projects.read")
            self.project(db,project)
            return [dict(r) for r in db.execute("SELECT * FROM strategic_events WHERE project_id=? ORDER BY id DESC LIMIT 100",(project,))]

    def create(self,g,objective,tasks,plan=None,learning=None):
        bounded(objective,2000)
        validate_graph(tasks)
        plan=validate_plan(plan,tasks)
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.propose")
            if plan["feedback_id"] is not None:
                g.require("learning.read")
                source=learning.get(plan["feedback_id"]) if learning else None
                if not source or source["state"]!="approved":
                    raise ValueError("Approved feedback required")
                plan["feedback_digest"]=hashlib.sha256(source["content"].encode()).hexdigest()
            db.execute("BEGIN IMMEDIATE")
            if plan["parent"] is not None:
                parent=self.detail(db,plan["parent"])
                if parent["state"]!="paused" or any(t["state"]=="running" for t in parent["tasks"]):
                    raise ValueError("Pause predecessor before revision")
                plan["checkpoint"]=checkpoint(parent)
            else:
                plan["checkpoint"]=None
            if db.execute("SELECT count(*) FROM strategic_projects").fetchone()[0]>=MAX_PROJECTS:
                raise ValueError("Project capacity reached")
            project=str(uuid4())
            created=now()
            db.execute("INSERT INTO strategic_projects VALUES (?,?,'draft',?,?)",(project,objective,created,created))
            db.executemany("INSERT INTO strategic_tasks(project_id,key,definition,state) VALUES (?,?,?,'pending')",
                           [(project,t["key"],json.dumps(t,ensure_ascii=False)) for t in tasks])
            db.execute("INSERT INTO strategic_metadata VALUES (?,?)",(project,json.dumps(plan,ensure_ascii=False)))
            self.event(db,project,None,"proposed")
            return self.detail(db,project)

    def transition(self,g,project,action,confirmed,skills=None,expected_checkpoint=None,agents=None):
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        rules={"approve":({"draft"},"active"),"pause":({"active"},"paused"),
               "resume":({"paused"},"active"),"cancel":({"draft","active","paused"},"cancelled")}
        if action not in rules:
            raise ValueError("Invalid project action")
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.review" if action=="approve" else "projects.control")
            epoch = g.epoch
            if action in {"approve","resume"}:
                self.check_contracts(g,db,project,skills)
            db.execute("BEGIN IMMEDIATE")
            item = self.project(db,project)
            if action == "resume":
                state = self.detail(db, project)
                self.require_recovery(state, epoch, "resume", "", expected_checkpoint)
                if agents is not None:
                    for task in state["tasks"]:
                        if task["state"] in {"completed", "awaiting_review"} or task["definition"]["kind"] != "agent":
                            continue
                        agents.controls.ticket(task["definition"]["arguments"]["role"], db)
            allowed,target=rules[action]
            if item["state"] not in allowed:
                raise ValueError("Invalid project state")
            if action=="approve":
                plan=self.metadata(db,project)
                if plan["parent"]:
                    parent=self.detail(db,plan["parent"])
                    if parent["state"]!="paused" or checkpoint(parent)!=plan["checkpoint"]:
                        raise ValueError("Predecessor changed; create a new revision")
                    db.execute("UPDATE strategic_projects SET state='superseded',updated_at=? WHERE id=?",(now(),plan["parent"]))
                    self.event(db,plan["parent"],None,"superseded")
            if action=="pause":
                db.execute("UPDATE strategic_tasks SET state='interrupted',claim=NULL WHERE project_id=? AND state='running'",(project,))
            if action=="cancel":
                db.execute("UPDATE strategic_tasks SET state='cancelled',claim=NULL WHERE project_id=? AND state!='completed'",(project,))
            db.execute("UPDATE strategic_projects SET state=?,updated_at=? WHERE id=?",(target,now(),project))
            db.execute("INSERT INTO strategic_control VALUES (?,1) ON CONFLICT(project_id) DO UPDATE SET revision=revision+1",(project,))
            self.event(db,project,None,action)
            result = self.detail(db,project)
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Project control revoked")
            return result

    def reconcile(self,g,project,key,confirmed,expected_checkpoint=None,skills=None,agents=None):
        # Retry only requeues an interrupted local transform or advisory task.
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.control")
            epoch = g.epoch
            if skills is not None:
                self.check_contracts(g, db, project, skills, task_key=key)
            db.execute("BEGIN IMMEDIATE")
            state = self.detail(db, project)
            self.require_recovery(state, epoch, "retry", key, expected_checkpoint)
            task = next(t for t in state["tasks"] if t["key"] == key)
            if agents is not None and task["definition"]["kind"] == "agent":
                agents.controls.ticket(task["definition"]["arguments"]["role"], db)
            if db.execute("UPDATE strategic_tasks SET state='pending',claim=NULL,result=NULL WHERE project_id=? AND key=? AND state IN ('failed','interrupted') AND attempts<2",(project,key)).rowcount!=1:
                raise ValueError("Task not retryable")
            self.event(db,project,key,"retry_authorized")
            result = self.detail(db,project)
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Retry revoked")
            return result

    def finish(self,g,project,key,note,confirmed):
        bounded(note,1000)
        if confirmed is not True:
            raise PermissionError("Explicit acceptance required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.review")
            epoch = g.epoch
            db.execute("BEGIN IMMEDIATE")
            if self.project(db,project)["state"]!="active":
                raise ValueError("Project not active")
            tasks=self.tasks(db,project)
            states={t["key"]:t["state"] for t in tasks}
            task=next((t for t in tasks if t["key"]==key),None)
            if task is None:
                raise KeyError("Unknown task")
            if task["definition"]["kind"]=="manual":
                if not self.ready(task,states):
                    raise ValueError("Manual task not ready")
            elif task["state"]!="awaiting_review":
                raise ValueError("Execution result not ready")
            if task["definition"]["kind"] == "agent":
                self.verified_handoff(project, task, tasks, task["result"])
            result={"acceptance_note":note,"execution":task["result"]}
            db.execute("UPDATE strategic_tasks SET state='completed',result=? WHERE project_id=? AND key=?",(json.dumps(result),project,key))
            db.execute("UPDATE strategic_projects SET updated_at=? WHERE id=?",(now(),project))
            self.event(db,project,key,"accepted")
            if not db.execute("SELECT 1 FROM strategic_tasks WHERE project_id=? AND state!='completed'",(project,)).fetchone():
                db.execute("UPDATE strategic_projects SET state='completed',updated_at=? WHERE id=?",(now(),project))
                self.event(db,project,None,"completed")
            result = self.detail(db,project)
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Acceptance revoked")
            return result

    def recover_abandoned_claims(self, g):
        # Caller holds the process lease. A running claim cannot belong to a
        # live compliant executor; never authorize a new attempt implicitly.
        with g.lock, closing(self.connect()) as db, db:
            if not db.execute("SELECT 1 FROM strategic_tasks WHERE state='running' LIMIT 1").fetchone():
                return False
            g.require("projects.run")
            epoch = g.epoch
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT project_id,key FROM strategic_tasks WHERE state='running'").fetchall()
            for row in rows:
                self.event(db,row["project_id"],row["key"],"interrupted")
            db.execute("UPDATE strategic_projects SET state='paused',updated_at=? WHERE state='active' AND id IN (SELECT project_id FROM strategic_tasks WHERE state='running')",(now(),))
            db.execute("UPDATE strategic_tasks SET state='interrupted',claim=NULL WHERE state='running'")
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Project recovery revoked")
            return bool(rows)

    def run(self,g,skills,project,key,confirmed,admit,agents=None):
        if confirmed is not True:
            raise PermissionError("Explicit execution required")
        with audit_budget(g, "project"), project_activity(self.path) as acquired:
            if not acquired:
                raise GenerationBusy("Project execution busy")
            if self.recover_abandoned_claims(g):
                raise ValueError("Interrupted projects recovered; read current checkpoint")
            return self._run(g,skills,project,key,confirmed,admit,agents)

    @staticmethod
    def accepted_agent_inputs(task, tasks):
        """Only direct, human-accepted results of a different specialist."""
        role=task["definition"]["arguments"]["role"]
        dependencies=set(task["definition"]["depends_on"])
        inputs=[]
        for prior in tasks:
            definition=prior["definition"]
            if prior["key"] not in dependencies or prior["state"]!="completed" or definition["kind"]!="agent" or definition["arguments"]["role"]==role:
                continue
            accepted=prior["result"]
            if not isinstance(accepted,dict) or not isinstance(accepted.get("acceptance_note"),str) or not accepted["acceptance_note"].strip():
                raise ValueError("Invalid accepted dependency")
            execution=accepted.get("execution")
            if not isinstance(execution,dict) or execution.get("agent")!=definition["arguments"]["role"] or not isinstance(execution.get("result"),str):
                raise ValueError("Invalid accepted specialist result")
            inputs.append({"task_key":prior["key"],"agent":execution["agent"],"excerpt":execution["result"][:500]})
            if len(inputs)==3:
                break
        return inputs

    @staticmethod
    def handoff_sources(inputs, tasks):
        """Bind full accepted source content, including text beyond the excerpt."""
        by_key = {task["key"]: task for task in tasks}
        return [{"key": item["task_key"], "definition": by_key[item["task_key"]]["definition"],
                 "attempts": by_key[item["task_key"]]["attempts"],
                 "result": by_key[item["task_key"]]["result"]} for item in inputs]

    @classmethod
    def handoff_digest(cls, project, task, attempt, inputs, tasks, result):
        payload = {"version": 1, "project": project, "target": task["definition"],
                   "attempt": attempt, "sources": cls.handoff_sources(inputs, tasks),
                   "execution": {k: v for k, v in result.items() if k != "handoff_sha256"}}
        return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                         allow_nan=False, separators=(",", ":")).encode()).hexdigest()

    @classmethod
    def verify_handoff_record(cls, project, task, tasks, execution):
        """Check persisted evidence against the current accepted dependency records.
        Legacy results have no digest and require exact matching excerpts.
        The digest is a consistency check, not a signature or authorization.
        """
        if (not isinstance(execution, dict) or execution.get("agent") != task["definition"]["arguments"]["role"]
                or not isinstance(execution.get("result"), str)):
            raise ValueError("Invalid specialist result")
        expected = cls.accepted_agent_inputs(task, tasks)
        recorded = execution.get("accepted_inputs", [])
        if not isinstance(recorded, list) or recorded != expected:
            raise ValueError("Handoff dependencies changed or invalid")
        if "handoff_sha256" in execution:
            digest = execution["handoff_sha256"]
            if (not expected or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or not hmac.compare_digest(digest, cls.handoff_digest(project, task, task["attempts"],
                                                                          expected, tasks, execution))):
                raise ValueError("Handoff evidence mismatch")
        return expected

    @classmethod
    def verify_source_chain(cls, project, inputs, tasks):
        """Check each reachable accepted source once; reject corrupted cycles."""
        by_key = {task["key"]: task for task in tasks}
        checked, visiting = set(), set()

        def visit(key):
            if key in checked:
                return
            if key in visiting:
                raise ValueError("Cyclic handoff evidence")
            visiting.add(key)
            prior = by_key[key]
            result = prior["result"]["execution"]
            sources = cls.verify_handoff_record(project, prior, tasks, result)
            for source in sources:
                visit(source["task_key"])
            visiting.remove(key)
            checked.add(key)

        for item in inputs:
            visit(item["task_key"])

    @classmethod
    def checked_agent_inputs(cls, project, task, tasks):
        inputs = cls.accepted_agent_inputs(task, tasks)
        cls.verify_source_chain(project, inputs, tasks)
        return inputs

    @classmethod
    def verified_handoff(cls, project, task, tasks, execution):
        inputs = cls.verify_handoff_record(project, task, tasks, execution)
        cls.verify_source_chain(project, inputs, tasks)
        return inputs

    def _run(self,g,skills,project,key,confirmed,admit,agents=None,expected_epoch=None,expected_revision=None,expected_agent_ticket=None):
        if confirmed is not True:
            raise PermissionError("Explicit execution required")
        claim=str(uuid4())
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.run")
            try:
                admit(self.path.parent)
            except (RuntimeError, OSError):
                audit_refusal(g, "batch" if expected_epoch is not None else "project", "resources")
                raise
            epoch=g.epoch
            declaration = db.execute("SELECT definition FROM strategic_tasks WHERE project_id=? AND key=?",
                                     (project, key)).fetchone()
            if declaration is None:
                raise KeyError("Unknown task")
            kind = json.loads(declaration[0])["kind"]
            if kind not in {"skill", "agent"}:
                raise ValueError("Task not executable")
            g.require("skills.run" if kind == "skill" else "agents.run")
            db.execute("BEGIN IMMEDIATE")
            if expected_revision is not None and self.control_revision(db,project)!=expected_revision:
                raise PermissionError("Batch control changed")
            if expected_epoch is not None and epoch!=expected_epoch:
                raise PermissionError("Batch revoked")
            if self.project(db,project)["state"]!="active":
                raise ValueError("Project not active")
            if db.execute("SELECT 1 FROM strategic_tasks WHERE state='running' LIMIT 1").fetchone():
                raise GenerationBusy("Project execution busy")
            tasks=self.tasks(db,project)
            states={t["key"]:t["state"] for t in tasks}
            task=next((t for t in tasks if t["key"]==key),None)
            if task is None:
                raise KeyError("Unknown task")
            kind=task["definition"]["kind"]
            if kind not in {"skill","agent"} or not self.ready(task,states) or task["attempts"]>=2:
                raise ValueError("Task not executable")
            args=task["definition"]["arguments"]
            if kind=="agent":
                if agents is None:
                    raise ValueError("Agent store unavailable")
                inputs = self.checked_agent_inputs(project, task, tasks)
                source_snapshot = self.handoff_sources(inputs, tasks)
                ticket = agents.controls.ticket(args["role"], db)
                from nexus.resources import snapshot
                profile=agents.controls.profile(args["role"],db)["profile"]
                require_ram(snapshot(self.path.parent), profile["minimum_available_ram_mib"])
                if expected_agent_ticket is not None and ticket != expected_agent_ticket:
                    raise PermissionError("Batch agent availability changed")
            if sum(t["attempts"] for t in tasks)>=self.metadata(db,project)["max_attempts"]:
                raise BudgetConflict("attempts", "Project attempt budget exhausted")
            db.execute("UPDATE strategic_tasks SET state='running',claim=?,attempts=attempts+1 WHERE project_id=? AND key=?",(claim,project,key))
            self.event(db,project,key,"claimed")
            if g.status()["stopped"] or g.epoch != epoch:
                raise PermissionError("Project claim revoked")
        try:
            with g.lock:
                g.require("projects.run")
                if g.epoch!=epoch:
                    raise PermissionError("Revoked")
                with closing(self.connect()) as db:
                    row=db.execute("SELECT claim FROM strategic_tasks WHERE project_id=? AND key=? AND state='running'",(project,key)).fetchone()
                    if not row or row["claim"]!=claim:
                        raise PermissionError("Claim revoked")
            deadline=monotonic()+5
            if kind=="skill":
                result=skills.run(g,**args)
            else:
                # The fixed advisory engine is side-effect-free. Keep the claim visible
                # and permit controls while it runs; commit only after revalidation.
                result=agents.advisory(args["role"], args["goal"])
                if inputs:
                    result["accepted_inputs"]=inputs
                    result["result"] += "\nReferências de tarefas anteriores aceitas para revisão:\n" + "\n".join(
                        source["agent"]+" / "+source["task_key"]+": "+source["excerpt"] for source in inputs)
                    result["handoff_sha256"] = self.handoff_digest(project, task, task["attempts"]+1,
                                                                    inputs, tasks, result)
            with g.lock,closing(self.connect()) as db,db:
                g.require("projects.run")
                if g.epoch!=epoch or monotonic()>=deadline:
                    raise PermissionError("Execution revoked or timed out")
                if kind == "agent":
                    g.require("agents.run")
                db.execute("BEGIN IMMEDIATE")
                if kind == "agent":
                    if agents.controls.ticket(args["role"], db) != ticket:
                        raise PermissionError("Agent availability changed")
                    observed = self.tasks(db,project)
                    if (inputs != self.checked_agent_inputs(project,task,observed)
                            or source_snapshot != self.handoff_sources(inputs,observed)):
                        raise PermissionError("Accepted dependencies changed")
                    current = next(item for item in observed if item["key"] == key)
                    self.verified_handoff(project, current, observed, result)
                    if inputs:
                        self.event(db,project,key,"agent_handoff")
                if self.project(db,project)["state"]!="active" or db.execute("UPDATE strategic_tasks SET state='awaiting_review',result=?,claim=NULL WHERE project_id=? AND key=? AND state='running' AND claim=?",(json.dumps(result),project,key,claim)).rowcount!=1:
                    raise PermissionError("Claim revoked")
                self.event(db,project,key,"result_ready")
                value = self.detail(db,project)
                if g.status()["stopped"] or g.epoch != epoch or monotonic()>=deadline:
                    raise PermissionError("Result publication revoked or timed out")
                return value
        except BaseException:
            with g.lock,closing(self.connect()) as db,db:
                if db.execute("UPDATE strategic_tasks SET state='failed',claim=NULL WHERE project_id=? AND key=? AND state='running' AND claim=?",(project,key,claim)).rowcount:
                    self.event(db,project,key,"failed")
            raise

    @staticmethod
    def control_revision(db,project):
        row=db.execute("SELECT revision FROM strategic_control WHERE project_id=?",(project,)).fetchone()
        return row[0] if row else 0

    @staticmethod
    def metadata(db,project):
        row=db.execute("SELECT plan FROM strategic_metadata WHERE project_id=?",(project,)).fetchone()
        return json.loads(row["plan"]) if row else validate_plan(None, [])

    def check_contracts(self,g,db,project,skills,task_key=None):
        tasks=self.tasks(db,project)
        runnable=None
        for task in tasks:
            if task_key is not None and task["key"] != task_key:
                continue
            if task["state"] in {"completed","awaiting_review"}:
                continue
            definition=task["definition"]
            if definition["kind"]=="skill":
                if skills is None:
                    raise ValueError("Skill catalog required")
                if runnable is None:
                    runnable={(x["slug"],x["version"]) for x in skills.discover(g)}
                args=definition["arguments"]
                if (args["slug"],args["version"]) not in runnable:
                    raise PermissionError("Skill reference unavailable")
            elif definition["kind"]=="agent":
                g.require("agents.run")

    def batch(self,g,skills,agents,project,keys,confirmed,admit,expected_checkpoint=None):
        if confirmed is not True:
            raise PermissionError("Explicit batch approval required")
        if not isinstance(keys,list) or not 1<=len(keys)<=3 or not all(isinstance(k,str) and KEY.fullmatch(k) for k in keys) or len(set(keys))!=len(keys):
            raise ValueError("Invalid batch")
        with audit_budget(g, "batch"), project_activity(self.path) as acquired:
            if not acquired:
                raise GenerationBusy("Project execution busy")
            if self.recover_abandoned_claims(g):
                raise ValueError("Interrupted projects recovered; read current checkpoint")
            tickets = {}
            with g.lock,closing(self.connect()) as db:
                g.require("projects.run")
                epoch=g.epoch
                db.execute("BEGIN")
                revision=self.control_revision(db,project)
                value=self.detail(db,project)
                if expected_checkpoint is not None and (
                        not isinstance(expected_checkpoint, str) or not expected_checkpoint.isascii()
                        or not hmac.compare_digest(checkpoint(value), expected_checkpoint)):
                    raise ValueError("Project changed; review current checkpoint")
                ready={t["key"] for t in value["tasks"] if t["ready"] and t["definition"]["kind"] in {"skill","agent"}}
                if not set(keys)<=ready:
                    raise ValueError("Batch not ready or exceeds budget")
                if value["attempts_used"]+len(keys)>value["plan"]["max_attempts"]:
                    raise BudgetConflict("attempts", "Batch not ready or exceeds budget")
                minimum_ram = 0
                for task in value["tasks"]:
                    definition = task["definition"]
                    if task["key"] in keys and definition["kind"] == "agent":
                        if agents is None:
                            raise ValueError("Agent store unavailable")
                        # Reject known bad inputs before any member spends budget.
                        # _run still checks each claim and publication for later drift.
                        self.checked_agent_inputs(project, task, value["tasks"])
                        role = definition["arguments"]["role"]
                        tickets[task["key"]] = agents.controls.ticket(role, db)
                        profile = agents.controls.profile(role, db)["profile"]
                        minimum_ram = max(minimum_ram, profile["minimum_available_ram_mib"])
                if minimum_ram:
                    # Serial batch. Preserve earlier attempts if a later member cannot fit.
                    from nexus.resources import snapshot
                    require_ram(snapshot(self.path.parent), minimum_ram)
            for key in keys:
                self._run(g,skills,project,key,True,admit,agents,expected_epoch=epoch,expected_revision=revision,expected_agent_ticket=tickets.get(key))
            return self.get(g,project)


def checkpoint(value):
    # Bind revision to exact predecessor state, controls and accepted evidence.
    payload={k:value[k] for k in ("id","objective","state","tasks","plan","control_revision")}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def validate_plan(plan,tasks):
    default={"alternatives":[],"risks":[],"assumptions":[],"milestones":[],
             "max_attempts":60,"parent":None,"feedback_id":None,"reason":""}
    if plan is None:
        return default
    from nexus.project_dot_budget import LIMITS, validate_limits
    if not isinstance(plan,dict) or not set(plan) <= default.keys() | LIMITS.keys():
        raise ValueError("Invalid plan metadata")
    validate_limits(plan)
    value=dict(default,**plan)
    for key in ("alternatives","risks","assumptions"):
        items=value[key]
        if not isinstance(items,list) or len(items)>5:
            raise ValueError("Invalid strategy details")
        for item in items:
            bounded(item,500)
    milestones=value["milestones"]
    if not isinstance(milestones,list) or len(milestones)>10 or not all(isinstance(k,str) and k in {t["key"] for t in tasks} for k in milestones) or len(set(milestones))!=len(milestones):
        raise ValueError("Invalid milestones")
    if type(value["max_attempts"]) is not int or not 1<=value["max_attempts"]<=60:
        raise ValueError("Invalid execution budget")
    from uuid import UUID
    for key in ("parent","feedback_id"):
        if value[key] is not None:
            if not isinstance(value[key],str):
                raise ValueError("Invalid reference")
            value[key]=str(UUID(value[key]))
    if value["parent"] is not None:
        bounded(value["reason"],1000)
    elif value["reason"]!="":
        raise ValueError("Revision reason requires predecessor")
    return value
