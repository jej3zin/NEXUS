from contextlib import closing
from nexus.memory import active_clause
from datetime import datetime, timezone
import sqlite3
from uuid import uuid4

def now():
    return datetime.now(timezone.utc).isoformat()

class LearningStore:
    def __init__(self,path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS learning_proposals (id TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, reviewed_at TEXT, review_note TEXT)")

    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw",uri=True)
        db.row_factory = sqlite3.Row
        return db

    def propose(self,kind,content,source,confidence):
        if kind not in {"feedback","correction","experience","knowledge"} or not content.strip() or len(content)>16000 or not source.strip() or len(source)>500 or not 0<=confidence<=1:
            raise ValueError("Invalid proposal")
        item = str(uuid4())
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO learning_proposals VALUES (?,?,?,?,?,'pending',?,NULL,NULL)",(item,kind,content,source,confidence,now()))
        return self.get(item)

    def get(self,item):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM learning_proposals WHERE id=?",(item,)).fetchone()
            return dict(row) if row else None

    def related(self, content):
        # Lexical candidates for human review, not a semantic contradiction verdict.
        import re
        words = list(dict.fromkeys(re.findall(r'\w{4,}', content.lower())))[:12]
        if not words:
            return []
        conditions = ' OR '.join('instr(lower(content),?)>0' for _ in words)
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute('SELECT id,content,source FROM memories WHERE ('+conditions+') AND '+active_clause(db)+' ORDER BY created_at DESC,id LIMIT 5',words)]

    def list(self):
        with closing(self.connect()) as db:
            items = [dict(row) for row in db.execute("SELECT * FROM learning_proposals ORDER BY created_at DESC,id LIMIT 100")]
        return items

    def review(self,item,decision,note):
        if decision not in {"approved","rejected"} or not note.strip() or len(note)>2000:
            raise ValueError("Invalid review")
        with closing(self.connect()) as db, db:
            if db.execute("UPDATE learning_proposals SET state=?,reviewed_at=?,review_note=? WHERE id=? AND state='pending'",(decision,now(),note,item)).rowcount != 1:
                raise ValueError("Proposal not pending")
            if decision == "approved":
                row = db.execute("SELECT content FROM learning_proposals WHERE id=?",(item,)).fetchone()
                db.execute("INSERT INTO memories(id,content,source,created_at) VALUES (?,?,?,?)",(str(uuid4()),row["content"],"learning:"+item,now()))
        return self.get(item)
