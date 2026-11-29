"""Local availability preferences, independent of Guardian permissions."""
from contextlib import closing
import sqlite3

CATALOG = {
    "planning": {"planner": "Planejamento de tarefas"},
    "memory": {"archivist": "Organização de conhecimento"},
    "review": {"reviewer": "Revisão de resultados"},
    "coding": {"developer": "Programação (reservado para integração futura)"},
}

class AgentControls:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS agent_availability (kind TEXT, name TEXT, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), PRIMARY KEY(kind,name))")
            db.execute("CREATE TABLE IF NOT EXISTS agent_availability_epoch (agent TEXT PRIMARY KEY, revision INTEGER NOT NULL)")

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

    def set(self, kind, name, enabled):
        if type(enabled) is not bool or not ((kind == "area" and name in CATALOG) or (kind == "agent" and any(name in a for a in CATALOG.values()))):
            raise ValueError("Invalid availability preference")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT enabled FROM agent_availability WHERE kind=? AND name=?", (kind, name)).fetchone()
            if bool(existing[0] if existing else True) == enabled:
                return
            db.execute("INSERT INTO agent_availability VALUES (?,?,?) ON CONFLICT(kind,name) DO UPDATE SET enabled=excluded.enabled", (kind,name,int(enabled)))
            if not enabled:
                names = list(CATALOG[name]) if kind == "area" else [name]
                for agent in names:
                    db.execute("INSERT INTO agent_availability_epoch VALUES (?,1) ON CONFLICT(agent) DO UPDATE SET revision=revision+1", (agent,))
                    db.execute("UPDATE agent_tasks SET state=CASE WHEN state='running' THEN 'stopping' ELSE 'interrupted' END WHERE agent=? AND state IN ('queued','running')", (agent,))

    def list(self):
        with closing(self.connect()) as db:
            prefs = {(k,n):bool(e) for k,n,e in db.execute("SELECT kind,name,enabled FROM agent_availability")}
        return [{"area":area,"enabled":prefs.get(("area",area),True),"agents":[
            {"name":name,"description":description,"enabled":prefs.get(("agent",name),True),
             "effective":prefs.get(("area",area),True) and prefs.get(("agent",name),True),
             "implemented":name!="developer"} for name,description in agents.items()]} for area,agents in CATALOG.items()]
