"""Local availability preferences, independent of Guardian permissions."""
from contextlib import closing
import sqlite3
import json
from datetime import datetime, timezone
from nexus.schema_objects import initialize_domain

CATALOG = {
    "planning": {"planner": "Planejamento de tarefas"},
    "memory": {"archivist": "Organização de conhecimento"},
    "review": {"reviewer": "Revisão de resultados"},
    "coding": {"developer": "Programação (reservado para integração futura)"},
}

TOOLS = frozenset({"memory_search","research_plan","skill_list","skill_run"})
DEFAULT_PROFILE = {"tools": sorted(TOOLS), "timeout_seconds":120,"max_tool_calls":3,
                   "context_tokens":4096,"output_tokens":512,"cpu_threads":2,
                   "minimum_available_ram_mib":512,"model":None}

def validate_profile(value):
    if not isinstance(value,dict) or set(value)!=set(DEFAULT_PROFILE):
        raise ValueError("Invalid profile fields")
    tools=value["tools"]
    if not isinstance(tools,list) or not all(isinstance(t,str) and t in TOOLS for t in tools) or len(tools)!=len(set(tools)):
        raise ValueError("Invalid tool selection")
    limits={"timeout_seconds":(5,120),"max_tool_calls":(0,3),"context_tokens":(512,4096),
            "output_tokens":(32,512),"cpu_threads":(1,2),"minimum_available_ram_mib":(512,32768)}
    for key,(low,high) in limits.items():
        if type(value[key]) is not int or not low<=value[key]<=high:
            raise ValueError("Invalid resource limit")
    model=value["model"]
    if model is not None and (not isinstance(model,str) or not model.strip() or len(model)>200 or model.endswith((":cloud","-cloud"))):
        raise ValueError("Invalid local model")
    return dict(value,tools=sorted(tools))


class AgentControls:
    def __init__(self, path, *, initialize=True):
        self.path = path
        if initialize:
            with closing(self.connect()) as db, db:
                initialize_domain(db, "agent_controls")
                initialize_domain(db, "agent_profiles")

    def connect(self):
        return sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw", uri=True)

    def enabled(self, agent, db=None):
        area = next((a for a, agents in CATALOG.items() if agent in agents), None)
        if area is None:
            return False
        if db is None:
            with closing(self.connect()) as connection:
                return self.enabled(agent, connection)
        return not db.execute("SELECT 1 FROM agent_availability WHERE enabled=0 AND ((kind='area' AND name=?) OR (kind='agent' AND name=?))", (area, agent)).fetchone()

    def require(self, agent):
        if not self.enabled(agent):
            raise PermissionError("Agent or area disabled")

    def ticket(self, agent, db=None):
        if db is None:
            with closing(self.connect()) as connection, connection:
                connection.execute("BEGIN")
                return self.ticket(agent, connection)
        if not self.enabled(agent, db):
            raise PermissionError("Agent or area disabled")
        row = db.execute("SELECT revision FROM agent_availability_epoch WHERE agent=?", (agent,)).fetchone()
        return row[0] if row else 0

    def profile(self, agent, db=None):
        if not any(agent in entries for entries in CATALOG.values()):
            raise ValueError("Unknown specialist")
        if db is None:
            with closing(self.connect()) as connection, connection:
                connection.execute("BEGIN")
                return self.profile(agent, connection)
        row=db.execute("SELECT profile FROM agent_profiles WHERE agent=?", (agent,)).fetchone()
        value=validate_profile(json.loads(row[0])) if row else dict(DEFAULT_PROFILE,tools=list(DEFAULT_PROFILE["tools"]))
        revision=db.execute("SELECT revision FROM agent_availability_epoch WHERE agent=?", (agent,)).fetchone()
        return {"profile":value,"revision":revision[0] if revision else 0}

    def configure(self, agent, value, expected_revision):
        value=validate_profile(value)
        if type(expected_revision) is not int or expected_revision<0:
            raise ValueError("Invalid revision")
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            prior=self.profile(agent,db)
            if prior["revision"]!=expected_revision:
                raise ValueError("Stale profile")
            if prior["profile"]==value:
                return prior
            db.execute("INSERT INTO agent_profiles VALUES (?,?) ON CONFLICT(agent) DO UPDATE SET profile=excluded.profile",(agent,json.dumps(value)))
            db.execute("INSERT INTO agent_availability_epoch VALUES (?,1) ON CONFLICT(agent) DO UPDATE SET revision=revision+1",(agent,))
            db.execute("UPDATE agent_tasks SET state='stopping' WHERE agent=? AND state IN ('running','pausing')",(agent,))
            updated=self.profile(agent,db)
            db.execute("INSERT INTO agent_profile_events(agent,timestamp,revision) VALUES (?,?,?)",(agent,datetime.now(timezone.utc).isoformat(),updated["revision"]))
            db.execute("DELETE FROM agent_profile_events WHERE id <= (SELECT max(id)-2000 FROM agent_profile_events)")
            return updated

    def profile_history(self,agent):
        self.profile(agent)
        with closing(self.connect()) as db:
            return [{"timestamp":t,"revision":r} for t,r in db.execute("SELECT timestamp,revision FROM agent_profile_events WHERE agent=? ORDER BY id DESC LIMIT 30",(agent,))]

    def set(self, kind, name, enabled):
        if type(enabled) is not bool or not ((kind == "all_optional" and name == "optional") or (kind == "area" and name in CATALOG) or (kind == "agent" and any(name in a for a in CATALOG.values()))):
            raise ValueError("Invalid availability preference")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if kind == "all_optional":
                # Explicit global operation applies only to catalog specializations.
                # Never includes Guardian, permissions, audit or the operational core.
                for area, agents in CATALOG.items():
                    self._set(db, "area", area, enabled)
                    for agent in agents:
                        self._set(db, "agent", agent, enabled)
                return
            self._set(db, kind, name, enabled)

    @staticmethod
    def _set(db, kind, name, enabled):
        existing = db.execute("SELECT enabled FROM agent_availability WHERE kind=? AND name=?", (kind, name)).fetchone()
        if bool(existing[0] if existing else True) == enabled:
            return
        db.execute("INSERT INTO agent_availability VALUES (?,?,?) ON CONFLICT(kind,name) DO UPDATE SET enabled=excluded.enabled", (kind,name,int(enabled)))
        if not enabled:
            names = list(CATALOG[name]) if kind == "area" else [name]
            for agent in names:
                db.execute("INSERT INTO agent_availability_epoch VALUES (?,1) ON CONFLICT(agent) DO UPDATE SET revision=revision+1", (agent,))
                db.execute("UPDATE agent_tasks SET state=CASE WHEN state IN ('running','pausing') THEN 'stopping' ELSE 'interrupted' END WHERE agent=? AND state IN ('queued','running','pausing','paused')", (agent,))

    def list(self):
        with closing(self.connect()) as db:
            prefs = {(k,n):bool(e) for k,n,e in db.execute("SELECT kind,name,enabled FROM agent_availability")}
        return [{"area":area,"enabled":prefs.get(("area",area),True),"agents":[
            {"name":name,"description":description,"enabled":prefs.get(("agent",name),True),
             "effective":prefs.get(("area",area),True) and prefs.get(("agent",name),True),
             "implemented":name!="developer"} for name,description in agents.items()]} for area,agents in CATALOG.items()]
