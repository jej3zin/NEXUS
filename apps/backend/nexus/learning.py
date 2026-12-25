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
            initialize_domain(db, "knowledge_lineage")
            initialize_domain(db, "knowledge_preference")

    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw",uri=True)
        db.row_factory = sqlite3.Row
        return db

    def propose(self,kind,content,source,confidence):
        if kind not in {"feedback","correction","experience","knowledge"} or not content.strip() or len(content)>16000 or not source.strip() or len(source)>500 or not 0<=confidence<=1:
            raise ValueError("Invalid proposal")
        if source.strip().casefold().startswith(("developer-observation:","developer-functional:","knowledge-import:")):
            raise ValueError("Reserved internal proposal source")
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
        from time import monotonic
        from hashlib import sha256
        from nexus.knowledge_preference import order_candidates
        from nexus.knowledge_retrieval import terms_for, match_score, excerpt, reported_metadata
        terms = terms_for(query)
        if not terms:
            return []
        # Only match the approved record AND its still-active memory copy.
        score = "nexus_knowledge_score(p.content,p.source)"
        with closing(self.connect()) as db:
            db.execute("PRAGMA busy_timeout=100")
            deadline = monotonic() + 0.15
            db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            def bounded_score(content, source):
                if monotonic() >= deadline:
                    raise sqlite3.OperationalError("Knowledge retrieval deadline")
                return match_score(content, source, terms)
            db.create_function("nexus_knowledge_score", 2, bounded_score)
            db.execute("BEGIN")
            rows = db.execute(
                "SELECT p.id,p.content,p.source,"
                "p.reviewed_at,(" + score + ") AS score "
                "FROM learning_proposals p JOIN memories ON memories.id=p.id "
                "AND memories.source='learning:'||p.id AND memories.content=p.content "
                "WHERE p.kind='knowledge' AND p.state='approved' AND p.reviewed_at IS NOT NULL "
                "AND " + active_clause(db) + " AND (" + score + ")>0 "
                "ORDER BY score DESC,p.reviewed_at DESC,p.id LIMIT 8").fetchall()
            candidates = [dict(row, content_digest=sha256(row["content"].encode("utf-8")).hexdigest()) for row in rows]
            results = []
            for item in order_candidates(db, candidates)[:2]:
                item.pop("content_digest")
                content = item.pop("content")
                item["text"] = excerpt(content, item["source"], terms)
                item["reported_metadata"] = reported_metadata(content, item["source"])
                results.append(item)
            return results

    def knowledge_review_plan(self, *, offset=0, limit=25, after_id=None):
        """Return a bounded offline review page; never rewrite or approve knowledge."""
        from time import monotonic
        from nexus.knowledge_review import REVIEW_INTERVAL_DAYS, review_hint, source_overlap, release_conflicts
        from nexus.knowledge_retrieval import reported_metadata
        if not 0 <= offset <= 100000 or not 1 <= limit <= 50:
            raise ValueError("Invalid review page")
        if after_id is not None:
            from uuid import UUID
            if offset != 0 or not isinstance(after_id, str) or (after_id and str(UUID(after_id)) != after_id):
                raise ValueError("Invalid review cursor")
        cursor_mode = after_id is not None
        with closing(self.connect()) as db:
            db.execute("PRAGMA busy_timeout=100")
            deadline = monotonic() + 0.15
            db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
            rows = db.execute(
                "SELECT p.id,p.source,p.reviewed_at,p.content FROM learning_proposals p "
                "JOIN memories ON memories.id=p.id AND memories.source='learning:'||p.id "
                "AND memories.content=p.content "
                "WHERE p.kind='knowledge' AND p.state='approved' AND " + active_clause(db) +
                (" AND p.id > ? ORDER BY p.id LIMIT ?" if cursor_mode else
                 " ORDER BY p.reviewed_at,p.id LIMIT ? OFFSET ?"),
                (after_id, limit+1) if cursor_mode else (limit+1, offset)
            ).fetchall()
        current = datetime.now(timezone.utc)
        items = []
        for row in rows[:limit]:
            item = dict(row, **review_hint(row["reviewed_at"], now=current))
            item["reported_metadata"] = reported_metadata(item.pop("content"), item["source"])
            items.append(item)
        return {"items": items, "review_interval_days": REVIEW_INTERVAL_DAYS,
                "next_offset": offset+limit if not cursor_mode and len(rows)>limit else None,
                "next_cursor": rows[limit-1]["id"] if cursor_mode and len(rows)>limit else None,
                "release_families_to_compare_on_page": source_overlap(items),
                "metadata_conflicts_on_page": release_conflicts(items),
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
