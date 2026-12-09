from contextlib import closing
from nexus.memory import active_clause
from datetime import datetime, timezone
import sqlite3
from uuid import uuid4
from nexus.schema_objects import initialize_domain

DEVELOPER_OBSERVATION_PREFIX = "developer-observation:v1:"
DEVELOPER_FUNCTIONAL_PREFIX = "developer-functional:v1:"

def now():
    return datetime.now(timezone.utc).isoformat()

class LearningStore:
    def __init__(self,path):
        self.path = path
        with closing(self.connect()) as db, db:
            initialize_domain(db, "learning")

    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw",uri=True)
        db.row_factory = sqlite3.Row
        return db

    def propose(self,kind,content,source,confidence):
        if kind not in {"feedback","correction","experience","knowledge"} or not content.strip() or len(content)>16000 or not source.strip() or len(source)>500 or not 0<=confidence<=1:
            raise ValueError("Invalid proposal")
        if source.strip().casefold().startswith(("developer-observation:","developer-functional:")):
            raise ValueError("Reserved Developer observation source")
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

    def search_approved_knowledge(self, query):
        """Small lexical retrieval over reviewed, active knowledge; no network or writes."""
        import re
        from time import monotonic
        ignored = {"about", "what", "when", "where", "which", "with", "this", "that",
                   "como", "qual", "quais", "quando", "onde", "sobre", "para", "isso",
                   "essa", "esse", "estamos", "hoje", "atual", "atualmente"}
        terms = list(dict.fromkeys(
            word for word in re.findall(r"[^\W_]+", query[:500].lower())
            if len(word) >= 4 and word not in ignored
        ))[:8]
        if not terms:
            return []
        # Only match the approved record AND its still-active memory copy.
        # Bound result count and text; SQL values are always parameterized.
        score = " + ".join("CASE WHEN instr(lower(p.content),?)>0 THEN 1 ELSE 0 END" for _ in terms)
        with closing(self.connect()) as db:
            # Optional chat retrieval must not stall on a busy database or a
            # large corpus. An interrupted query is handled by the caller.
            db.execute("PRAGMA busy_timeout=100")
            deadline = monotonic() + 0.15
            db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            rows = db.execute(
                "SELECT p.id,p.content,substr(p.source,1,180) AS source,"
                "p.reviewed_at,(" + score + ") AS score "
                "FROM learning_proposals p JOIN memories ON memories.id=p.id "
                "AND memories.source='learning:'||p.id AND memories.content=p.content "
                "WHERE p.kind='knowledge' AND p.state='approved' AND p.reviewed_at IS NOT NULL "
                "AND " + active_clause(db) + " AND (" + score + ")>0 "
                "ORDER BY score DESC,p.reviewed_at DESC,p.id LIMIT 2", terms + terms)
            results = []
            for row in rows:
                item = dict(row)
                text = item.pop("content")
                lowered = text.lower()
                positions = [lowered.find(term) for term in terms if term in lowered]
                start = max(0, min(positions, default=0) - 80)
                item["text"] = ("…" if start else "") + text[start:start+318]
                if start+318 < len(text):
                    item["text"] += "…"
                results.append(item)
            return results

    def knowledge_review_plan(self, *, offset=0, limit=25):
        """Return a bounded offline review page; never rewrite or approve knowledge."""
        from time import monotonic
        from nexus.knowledge_review import REVIEW_INTERVAL_DAYS, review_hint, source_overlap
        if not 0 <= offset <= 100000 or not 1 <= limit <= 50:
            raise ValueError("Invalid review page")
        with closing(self.connect()) as db:
            db.execute("PRAGMA busy_timeout=100")
            deadline = monotonic() + 0.15
            db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            rows = db.execute(
                "SELECT p.id,p.source,p.reviewed_at FROM learning_proposals p "
                "JOIN memories ON memories.id=p.id AND memories.source='learning:'||p.id "
                "AND memories.content=p.content "
                "WHERE p.kind='knowledge' AND p.state='approved' AND " + active_clause(db) +
                " ORDER BY p.reviewed_at,p.id LIMIT ? OFFSET ?", (limit+1, offset)
            ).fetchall()
        current = datetime.now(timezone.utc)
        items = [dict(row, **review_hint(row["reviewed_at"], now=current)) for row in rows[:limit]]
        return {"items": items, "review_interval_days": REVIEW_INTERVAL_DAYS,
                "next_offset": offset+limit if len(rows)>limit else None,
                "release_families_to_compare_on_page": source_overlap(items),
                "generated_at": current.isoformat(), "network_used": False,
                "requires_human_review": True}

    def list(self):
        with closing(self.connect()) as db:
            items = [dict(row) for row in db.execute("SELECT * FROM learning_proposals ORDER BY created_at DESC,id LIMIT 100")]
        return items

    def review(self,item,decision,note):
        if decision not in {"approved","rejected"} or not note.strip() or len(note)>2000:
            raise ValueError("Invalid review")
        with closing(self.connect()) as db, db:
            reviewed_at = now()
            if db.execute("UPDATE learning_proposals SET state=?,reviewed_at=?,review_note=? WHERE id=? AND state='pending'",(decision,reviewed_at,note,item)).rowcount != 1:
                raise ValueError("Proposal not pending")
            if decision == "approved":
                row = db.execute("SELECT kind,content,source,confidence FROM learning_proposals WHERE id=?",(item,)).fetchone()
                origin = row["source"].strip().casefold()
                if origin.startswith("developer-functional:"):
                    from nexus.developer_functional_learning import verify_stored_functional
                    verify_stored_functional(item,row["kind"],row["content"],row["source"],row["confidence"],db)
                elif origin.startswith("developer-observation:"):
                    from nexus.developer_learning import verify_stored_observation
                    verify_stored_observation(item,row["kind"],row["content"],row["source"],row["confidence"])
                db.execute("INSERT INTO memories(id,content,source,created_at) VALUES (?,?,?,?)",(item,row["content"],"learning:"+item,reviewed_at))
        return self.get(item)
