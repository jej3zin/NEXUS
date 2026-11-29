"""Persistent, explicitly approved project graphs. No background worker or external effects."""
from contextlib import closing
from datetime import datetime, timezone
import json
import re
import sqlite3
from time import monotonic
from threading import Lock
from uuid import uuid4

from nexus.skills import SLUG, validate_input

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
            if not isinstance(args,dict) or set(args)!={"slug","version","text"}:
                raise ValueError("Invalid skill arguments")
            if not isinstance(args["slug"],str) or not SLUG.fullmatch(args["slug"]) or type(args["version"]) is not int or not 1<=args["version"]<=100:
                raise ValueError("Invalid skill reference")
            validate_input(args["text"])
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
        self.execution=Lock()
        with closing(self.connect()) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS strategic_projects (
                id TEXT PRIMARY KEY, objective TEXT NOT NULL, state TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS strategic_tasks (
                project_id TEXT NOT NULL, key TEXT NOT NULL, definition TEXT NOT NULL,
                state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                claim TEXT, result TEXT, PRIMARY KEY(project_id,key))""")
            db.execute("""CREATE TABLE IF NOT EXISTS strategic_events (
                id INTEGER PRIMARY KEY, project_id TEXT NOT NULL, task_key TEXT,
                action TEXT NOT NULL, timestamp TEXT NOT NULL)""")
            # A restart never resumes or retries an interrupted claim automatically.
            db.execute("BEGIN IMMEDIATE")
            for row in db.execute("SELECT project_id,key FROM strategic_tasks WHERE state='running'").fetchall():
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

    def detail(self,db,project):
        value=self.project(db,project)
        tasks=self.tasks(db,project)
        states={t["key"]:t["state"] for t in tasks}
        for task in tasks:
            task["ready"]=value["state"]=="active" and self.ready(task,states)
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
            return self.detail(db,project)

    def audit(self,g,project):
        with g.lock,closing(self.connect()) as db:
            g.require("projects.read")
            self.project(db,project)
            return [dict(r) for r in db.execute("SELECT * FROM strategic_events WHERE project_id=? ORDER BY id DESC LIMIT 100",(project,))]

    def create(self,g,objective,tasks):
        bounded(objective,2000)
        validate_graph(tasks)
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.propose")
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM strategic_projects").fetchone()[0]>=MAX_PROJECTS:
                raise ValueError("Project capacity reached")
            project=str(uuid4())
            created=now()
            db.execute("INSERT INTO strategic_projects VALUES (?,?,'draft',?,?)",(project,objective,created,created))
            db.executemany("INSERT INTO strategic_tasks(project_id,key,definition,state) VALUES (?,?,?,'pending')",
                           [(project,t["key"],json.dumps(t,ensure_ascii=False)) for t in tasks])
            self.event(db,project,None,"proposed")
            return self.detail(db,project)

    def transition(self,g,project,action,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        rules={"approve":({"draft"},"active"),"pause":({"active"},"paused"),
               "resume":({"paused"},"active"),"cancel":({"draft","active","paused"},"cancelled")}
        if action not in rules:
            raise ValueError("Invalid project action")
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.review" if action=="approve" else "projects.control")
            db.execute("BEGIN IMMEDIATE")
            item=self.project(db,project)
            allowed,target=rules[action]
            if item["state"] not in allowed:
                raise ValueError("Invalid project state")
            if action=="pause":
                db.execute("UPDATE strategic_tasks SET state='interrupted',claim=NULL WHERE project_id=? AND state='running'",(project,))
            if action=="cancel":
                db.execute("UPDATE strategic_tasks SET state='cancelled',claim=NULL WHERE project_id=? AND state!='completed'",(project,))
            db.execute("UPDATE strategic_projects SET state=?,updated_at=? WHERE id=?",(target,now(),project))
            self.event(db,project,None,action)
            return self.detail(db,project)

    def reconcile(self,g,project,key,confirmed):
        # Only current side-effect-free skill tasks may be retried, explicitly, max 2 attempts.
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.control")
            db.execute("BEGIN IMMEDIATE")
            if self.project(db,project)["state"] not in {"active","paused"}:
                raise ValueError("Project not recoverable")
            if db.execute("UPDATE strategic_tasks SET state='pending',claim=NULL,result=NULL WHERE project_id=? AND key=? AND state IN ('failed','interrupted') AND attempts<2",(project,key)).rowcount!=1:
                raise ValueError("Task not retryable")
            self.event(db,project,key,"retry_authorized")
            return self.detail(db,project)

    def finish(self,g,project,key,note,confirmed):
        bounded(note,1000)
        if confirmed is not True:
            raise PermissionError("Explicit acceptance required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.review")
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
                raise ValueError("Skill result not ready")
            result={"acceptance_note":note,"execution":task["result"]}
            db.execute("UPDATE strategic_tasks SET state='completed',result=? WHERE project_id=? AND key=?",(json.dumps(result),project,key))
            db.execute("UPDATE strategic_projects SET updated_at=? WHERE id=?",(now(),project))
            self.event(db,project,key,"accepted")
            if not db.execute("SELECT 1 FROM strategic_tasks WHERE project_id=? AND state!='completed'",(project,)).fetchone():
                db.execute("UPDATE strategic_projects SET state='completed',updated_at=? WHERE id=?",(now(),project))
                self.event(db,project,None,"completed")
            return self.detail(db,project)

    def run(self,g,skills,project,key,confirmed,admit):
        if not self.execution.acquire(blocking=False):
            raise ValueError("Project execution busy")
        try:
            return self._run(g,skills,project,key,confirmed,admit)
        finally:
            self.execution.release()

    def _run(self,g,skills,project,key,confirmed,admit):
        if confirmed is not True:
            raise PermissionError("Explicit execution required")
        claim=str(uuid4())
        with g.lock,closing(self.connect()) as db,db:
            g.require("projects.run")
            g.require("skills.run")
            admit(self.path.parent)
            epoch=g.epoch
            db.execute("BEGIN IMMEDIATE")
            if self.project(db,project)["state"]!="active":
                raise ValueError("Project not active")
            if db.execute("SELECT 1 FROM strategic_tasks WHERE state='running' LIMIT 1").fetchone():
                raise ValueError("Project execution busy")
            tasks=self.tasks(db,project)
            states={t["key"]:t["state"] for t in tasks}
            task=next((t for t in tasks if t["key"]==key),None)
            if task is None:
                raise KeyError("Unknown task")
            if task["definition"]["kind"]!="skill" or not self.ready(task,states) or task["attempts"]>=2:
                raise ValueError("Task not executable")
            args=task["definition"]["arguments"]
            db.execute("UPDATE strategic_tasks SET state='running',claim=?,attempts=attempts+1 WHERE project_id=? AND key=?",(claim,project,key))
            self.event(db,project,key,"claimed")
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
            result=skills.run(g,**args)
            with g.lock,closing(self.connect()) as db,db:
                g.require("projects.run")
                if g.epoch!=epoch or monotonic()>=deadline:
                    raise PermissionError("Execution revoked or timed out")
                db.execute("BEGIN IMMEDIATE")
                if self.project(db,project)["state"]!="active" or db.execute("UPDATE strategic_tasks SET state='awaiting_review',result=?,claim=NULL WHERE project_id=? AND key=? AND state='running' AND claim=?",(json.dumps(result),project,key,claim)).rowcount!=1:
                    raise PermissionError("Claim revoked")
                self.event(db,project,key,"result_ready")
                return self.detail(db,project)
        except BaseException:
            with g.lock,closing(self.connect()) as db,db:
                if db.execute("UPDATE strategic_tasks SET state='failed',claim=NULL WHERE project_id=? AND key=? AND state='running' AND claim=?",(project,key,claim)).rowcount:
                    self.event(db,project,key,"failed")
            raise
