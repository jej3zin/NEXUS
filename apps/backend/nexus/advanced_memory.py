"""Additive local memory metadata and explicit knowledge links."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import sqlite3
import re
from uuid import UUID

LAYERS=("episodic","semantic","personal","operational","procedural","archived")
RELATIONS=("supports","contradicts","relates","duplicates")
MAX_LINKS=2000
MAX_MANAGED=2000


def ident(value):
    if not isinstance(value,str):
        raise ValueError("Invalid memory identifier")
    return str(UUID(value))


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError("Invalid text")
    return value


class AdvancedMemory:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS memory_metadata (
                memory_id TEXT PRIMARY KEY, layer TEXT NOT NULL, revision INTEGER NOT NULL,
                pinned INTEGER NOT NULL, review_after TEXT, updated_at TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS memory_links (
                left_id TEXT NOT NULL, right_id TEXT NOT NULL, relation TEXT NOT NULL,
                provenance TEXT NOT NULL, created_at TEXT NOT NULL,
                PRIMARY KEY(left_id,right_id,relation))""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS advanced_memory_cleanup
                AFTER DELETE ON memories BEGIN
                DELETE FROM memory_metadata WHERE memory_id=OLD.id;
                DELETE FROM memory_links WHERE left_id=OLD.id OR right_id=OLD.id;
                END""")

    def connect(self):
        db=sqlite3.connect(self.path.absolute().as_uri()+"?mode=rw",uri=True,timeout=0.5)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA secure_delete=ON")
        return db

    @staticmethod
    def row(db,memory_id):
        row=db.execute("""SELECT m.*,coalesce(a.layer,'unclassified') AS layer,
            coalesce(a.revision,0) AS revision,coalesce(a.pinned,0) AS pinned,
            a.review_after,a.updated_at FROM memories m LEFT JOIN memory_metadata a
            ON a.memory_id=m.id WHERE m.id=?""",(ident(memory_id),)).fetchone()
        if row is None:
            raise KeyError("Unknown memory")
        result=dict(row)
        result["pinned"]=bool(result["pinned"])
        result["digest"]=digest(result["content"])
        return result

    def get(self,g,memory_id):
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            return self.row(db,memory_id)

    def classify(self,g,memory_id,layer,pinned,review_after,expected_revision,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit classification required")
        if layer not in LAYERS or type(pinned) is not bool or type(expected_revision) is not int or expected_revision<0:
            raise ValueError("Invalid metadata")
        if review_after is not None:
            if not isinstance(review_after,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",review_after):
                raise ValueError("Expected ISO calendar date")
            datetime.strptime(review_after,"%Y-%m-%d")
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.write")
            g.require("memory.read")
            db.execute("BEGIN IMMEDIATE")
            row=self.row(db,memory_id)
            if row["revision"]!=expected_revision:
                raise ValueError("Stale revision")
            if layer=="archived" and (row["pinned"] or pinned or row["source"].startswith("learning:")):
                raise PermissionError("Protected memory")
            if row["revision"]==0 and db.execute("SELECT count(*) FROM memory_metadata").fetchone()[0]>=MAX_MANAGED:
                raise ValueError("Metadata capacity")
            db.execute("""INSERT INTO memory_metadata VALUES (?,?,?,?,?,?)
                ON CONFLICT(memory_id) DO UPDATE SET layer=excluded.layer,revision=excluded.revision,
                pinned=excluded.pinned,review_after=excluded.review_after,updated_at=excluded.updated_at""",
                (row["id"],layer,expected_revision+1,int(pinned),review_after,now()))
            return self.row(db,memory_id)

    def link(self,g,left,right,relation,provenance,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit link required")
        left,right=ident(left),ident(right)
        if left==right or relation not in RELATIONS:
            raise ValueError("Invalid relation")
        text(provenance,500)
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.write")
            g.require("memory.read")
            db.execute("BEGIN IMMEDIATE")
            self.row(db,left)
            self.row(db,right)
            if db.execute("SELECT count(*) FROM memory_links").fetchone()[0]>=MAX_LINKS:
                raise ValueError("Graph capacity")
            if db.execute("SELECT 1 FROM memory_links WHERE left_id=? AND right_id=? AND relation=?",(left,right,relation)).fetchone():
                raise ValueError("Duplicate link")
            db.execute("INSERT INTO memory_links VALUES (?,?,?,?,?)",(left,right,relation,provenance,now()))
            return {"left_id":left,"right_id":right,"relation":relation,"verified":False}

    def graph(self,g,memory_id):
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            row=self.row(db,memory_id)
            edges=[dict(x) for x in db.execute("""SELECT * FROM memory_links
                WHERE left_id=? OR right_id=? ORDER BY left_id,right_id,relation LIMIT 100""",(row["id"],row["id"]))]
            return {"memory_id":row["id"],"edges":edges,"verified":False,"limit":100}

    def search(self,g,query,limit=20,include_archived=False):
        text(query,500)
        if type(limit) is not int or not 1<=limit<=50 or type(include_archived) is not bool:
            raise ValueError("Invalid search limits")
        # Bounded candidate window; graph expansion is one hop, not causal inference.
        terms=list(dict.fromkeys(re.findall(r"\w+",query.casefold())))[:12]
        if not terms:
            raise ValueError("No search terms")
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            rows=db.execute("""SELECT m.id,m.content FROM memories m
                LEFT JOIN memory_metadata a ON a.memory_id=m.id
                WHERE (? OR coalesce(a.layer,'unclassified')!='archived')
                ORDER BY m.created_at DESC,m.id LIMIT 500""",(int(include_archived),)).fetchall()
            candidates={row["id"]:sum(t in row["content"].casefold() for t in terms) for row in rows}
            seeds=sorted((i for i in candidates if candidates[i]),key=lambda i:(-candidates[i],i))[:20]
            related=set()
            for seed in seeds:
                for edge in db.execute("SELECT left_id,right_id FROM memory_links WHERE left_id=? OR right_id=? ORDER BY left_id,right_id,relation LIMIT 50",(seed,seed)):
                    other=edge["right_id"] if edge["left_id"]==seed else edge["left_id"]
                    if other in candidates:
                        related.add(other)
            ranked=sorted(set(seeds)|related,key=lambda i:(-candidates[i],i))[:limit]
            return {"items":[dict(self.row(db,i),matched_terms=candidates[i],related=i in related) for i in ranked],
                    "candidate_count":len(rows),"method":"lexical_graph","window_limit":500}

    def review_candidates(self,g):
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            rows=db.execute("""SELECT m.id FROM memories m JOIN memory_metadata a ON a.memory_id=m.id
                WHERE a.review_after<=? AND a.pinned=0 AND a.layer!='archived'
                AND m.source NOT LIKE 'learning:%' ORDER BY a.review_after,m.id LIMIT 100""",
                (datetime.now(timezone.utc).date().isoformat(),)).fetchall()
            return [self.row(db,r["id"]) for r in rows]

    def duplicates(self,g):
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            groups={}
            for row in db.execute("SELECT id,content FROM memories ORDER BY created_at DESC,id LIMIT 500"):
                groups.setdefault(digest(row["content"]),[]).append(row["id"])
            return [{"digest":sha,"ids":ids} for sha,ids in groups.items() if len(ids)>1]
