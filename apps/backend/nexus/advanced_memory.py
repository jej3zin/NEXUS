"""Additive local memory metadata and explicit knowledge links."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import sqlite3
import re
from uuid import UUID
from nexus import memory_graph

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
            db.execute("""CREATE TABLE IF NOT EXISTS memory_usage (
                memory_id TEXT PRIMARY KEY, last_used TEXT NOT NULL, uses INTEGER NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS memory_usage_cleanup AFTER DELETE ON memories
                BEGIN DELETE FROM memory_usage WHERE memory_id=OLD.id; END""")
            db.execute("""CREATE TABLE IF NOT EXISTS memory_history (
                memory_id TEXT NOT NULL, revision INTEGER NOT NULL, content TEXT NOT NULL,
                digest TEXT NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL,
                PRIMARY KEY(memory_id,revision))""")
            db.execute("""CREATE TABLE IF NOT EXISTS memory_vectors (
                memory_id TEXT PRIMARY KEY, digest TEXT NOT NULL, model TEXT NOT NULL,
                vector TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS memory_entities (
                memory_id TEXT NOT NULL, name TEXT NOT NULL, provenance TEXT NOT NULL,
                PRIMARY KEY(memory_id,name))""")
            db.execute("""CREATE TABLE IF NOT EXISTS memory_exports (
                memory_id TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(memory_id,digest))""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS memory_protected_delete BEFORE DELETE ON memories
                WHEN OLD.source LIKE 'learning:%' OR EXISTS(SELECT 1 FROM memory_metadata WHERE memory_id=OLD.id AND pinned=1)
                OR EXISTS(SELECT 1 FROM memory_exports WHERE memory_id=OLD.id)
                BEGIN SELECT RAISE(ABORT,'protected memory'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS memory_protected_update BEFORE UPDATE OF content ON memories
                WHEN OLD.source LIKE 'learning:%' OR EXISTS(SELECT 1 FROM memory_metadata WHERE memory_id=OLD.id AND pinned=1)
                BEGIN SELECT RAISE(ABORT,'protected memory'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS memory_vector_invalidate AFTER UPDATE OF content ON memories
                BEGIN DELETE FROM memory_vectors WHERE memory_id=OLD.id; END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS memory_vector_archive_insert AFTER INSERT ON memory_metadata
                WHEN NEW.layer='archived' BEGIN DELETE FROM memory_vectors WHERE memory_id=NEW.memory_id; END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS memory_vector_archive_update AFTER UPDATE OF layer ON memory_metadata
                WHEN NEW.layer='archived' BEGIN DELETE FROM memory_vectors WHERE memory_id=NEW.memory_id; END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS memory_extended_cleanup AFTER DELETE ON memories BEGIN
                DELETE FROM memory_history WHERE memory_id=OLD.id;
                DELETE FROM memory_vectors WHERE memory_id=OLD.id;
                DELETE FROM memory_entities WHERE memory_id=OLD.id;
                END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS advanced_memory_cleanup
                AFTER DELETE ON memories BEGIN
                DELETE FROM memory_metadata WHERE memory_id=OLD.id;
                DELETE FROM memory_links WHERE left_id=OLD.id OR right_id=OLD.id;
                END""")
            from nexus.routed_memory_vectors import initialize
            initialize(db)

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
            if layer=="archived" and (row["pinned"] or pinned or row["source"].lower().startswith("learning:")):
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

    def graph_overview(self, guardian, query, offset, limit):
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("memory.read")
            db.execute("BEGIN")
            return memory_graph.overview(db, query, offset, limit)

    def graph_detail(self, guardian, memory_id):
        with guardian.lock, closing(self.connect()) as db, db:
            guardian.require("memory.read")
            db.execute("BEGIN")
            return memory_graph.detail(db, ident(memory_id))

    def graph(self,g,memory_id):
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            row=self.row(db,memory_id)
            edges=[dict(x) for x in db.execute("""SELECT * FROM memory_links
                WHERE left_id=? OR right_id=? ORDER BY left_id,right_id,relation LIMIT 100""",(row["id"],row["id"]))]
            entities=[dict(x) for x in db.execute("SELECT name,provenance FROM memory_entities WHERE memory_id=? ORDER BY name LIMIT 20",(row["id"],))]
            return {"memory_id":row["id"],"edges":edges,"entities":entities,"verified":False,"limit":100}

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
                for match in db.execute("""SELECT DISTINCT b.memory_id FROM memory_entities a JOIN memory_entities b ON a.name=b.name
                        WHERE a.memory_id=? AND b.memory_id!=? ORDER BY b.memory_id LIMIT 50""",(seed,seed)):
                    if match["memory_id"] in candidates:
                        related.add(match["memory_id"])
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
                LEFT JOIN memory_usage u ON u.memory_id=m.id
                WHERE a.review_after<=? AND a.pinned=0 AND a.layer!='archived'
                AND (u.last_used IS NULL OR date(u.last_used)<=date(?,'-30 days'))
                AND m.source NOT LIKE 'learning:%' ORDER BY a.review_after,coalesce(u.uses,0),m.id LIMIT 100""",
                (datetime.now(timezone.utc).date().isoformat(),datetime.now(timezone.utc).date().isoformat())).fetchall()
            return [self.row(db,r["id"]) for r in rows]

    def duplicates(self,g):
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            groups={}
            for row in db.execute("SELECT id,content FROM memories ORDER BY created_at DESC,id LIMIT 500"):
                groups.setdefault(digest(row["content"]),[]).append(row["id"])
            return [{"digest":sha,"ids":ids} for sha,ids in groups.items() if len(ids)>1]


    def change_content(self,g,memory_id,content,expected_digest,expected_revision,note,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit content revision required")
        text(content,16000)
        text(note,500)
        if type(expected_revision) is not int or expected_revision<0:
            raise ValueError("Invalid revision")
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.read")
            g.require("memory.write")
            db.execute("BEGIN IMMEDIATE")
            row=self.row(db,memory_id)
            if row["pinned"] or row["source"].lower().startswith("learning:"):
                raise PermissionError("Protected memory")
            if row["digest"]!=expected_digest or row["revision"]!=expected_revision:
                raise ValueError("Stale content or revision")
            if row["content"]==content:
                raise ValueError("No content change")
            if db.execute("SELECT count(*) FROM memory_history WHERE memory_id=?",(row["id"],)).fetchone()[0]>=20:
                raise ValueError("History capacity; create a new memory instead")
            if row["revision"]==0 and db.execute("SELECT count(*) FROM memory_metadata").fetchone()[0]>=MAX_MANAGED:
                raise ValueError("Metadata capacity")
            db.execute("INSERT INTO memory_history VALUES (?,?,?,?,?,?)",
                       (row["id"],row["revision"],row["content"],row["digest"],note,now()))
            db.execute("UPDATE memories SET content=? WHERE id=?",(content,row["id"]))
            db.execute("""INSERT INTO memory_metadata VALUES (?,?,?,?,?,?)
                ON CONFLICT(memory_id) DO UPDATE SET revision=excluded.revision,updated_at=excluded.updated_at""",
                (row["id"],row["layer"],row["revision"]+1,int(row["pinned"]),row["review_after"],now()))
            return self.row(db,row["id"])

    def history(self,g,memory_id):
        with g.lock,closing(self.connect()) as db:
            g.require("memory.read")
            row=self.row(db,memory_id)
            return [dict(x) for x in db.execute("SELECT * FROM memory_history WHERE memory_id=? ORDER BY revision DESC",(row["id"],))]

    def consolidate(self,g,keep,duplicate,expected_digest,expected_revision,note,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit consolidation required")
        text(note,500)
        keep,duplicate=ident(keep),ident(duplicate)
        if keep==duplicate or type(expected_revision) is not int:
            raise ValueError("Invalid consolidation")
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.read")
            g.require("memory.write")
            db.execute("BEGIN IMMEDIATE")
            a,b=self.row(db,keep),self.row(db,duplicate)
            if a["layer"]=="archived" or b["layer"]=="archived" or a["digest"]!=expected_digest or b["digest"]!=expected_digest or b["revision"]!=expected_revision:
                raise ValueError("Duplicate changed or archived")
            if b["pinned"] or b["source"].lower().startswith("learning:"):
                raise PermissionError("Protected duplicate")
            if b["revision"]==0 and db.execute("SELECT count(*) FROM memory_metadata").fetchone()[0]>=MAX_MANAGED:
                raise ValueError("Metadata capacity")
            if db.execute("SELECT count(*) FROM memory_links").fetchone()[0]>=MAX_LINKS:
                raise ValueError("Graph capacity")
            db.execute("INSERT OR IGNORE INTO memory_links VALUES (?,?,?,?,?)",(duplicate,keep,"duplicates",note,now()))
            db.execute("""INSERT INTO memory_metadata VALUES (?,'archived',?,0,NULL,?)
                ON CONFLICT(memory_id) DO UPDATE SET layer='archived',revision=excluded.revision,updated_at=excluded.updated_at""",
                (duplicate,b["revision"]+1,now()))
            return {"retained":keep,"archived":duplicate,"deleted":False}

    def unlink(self,g,left,right,relation,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit unlink required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.write")
            if not db.execute("DELETE FROM memory_links WHERE left_id=? AND right_id=? AND relation=?",
                              (ident(left),ident(right),relation)).rowcount:
                raise KeyError("Unknown link")
            return {"removed":True}

    def entity(self,g,memory_id,name,provenance,confirmed,remove=False):
        if confirmed is not True:
            raise PermissionError("Explicit entity action required")
        name=text(name,100).strip().casefold()
        text(provenance,500)
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.read")
            g.require("memory.write")
            db.execute("BEGIN IMMEDIATE")
            row=self.row(db,memory_id)
            if remove:
                if not db.execute("DELETE FROM memory_entities WHERE memory_id=? AND name=?",(row["id"],name)).rowcount:
                    raise KeyError("Unknown entity")
            else:
                if db.execute("SELECT count(*) FROM memory_entities").fetchone()[0]>=4000 or db.execute("SELECT count(*) FROM memory_entities WHERE memory_id=?",(row["id"],)).fetchone()[0]>=20:
                    raise ValueError("Entity capacity")
                db.execute("INSERT INTO memory_entities VALUES (?,?,?) ON CONFLICT(memory_id,name) DO UPDATE SET provenance=excluded.provenance",
                           (row["id"],name,provenance))
            return {"memory_id":row["id"],"name":name,"removed":remove,"verified":False}


    def clear_index(self,g,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit cache removal required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.write")
            count=db.execute("DELETE FROM memory_vectors").rowcount
            count+=db.execute("DELETE FROM routed_memory_vectors").rowcount
            return {"removed":count}

    def delete(self,g,memory_id,expected_digest,expected_revision,confirmed):
        import os
        if confirmed is not True:
            raise PermissionError("Explicit deletion required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.read")
            g.require("memory.delete")
            db.execute("BEGIN IMMEDIATE")
            row=self.row(db,memory_id)
            if row["digest"]!=expected_digest or type(expected_revision) is not int or row["revision"]!=expected_revision:
                raise ValueError("Stale memory")
            legacy=self.path.parent/"Vault"/(row["id"]+".md")
            if os.path.lexists(legacy):
                raise ValueError("Remove or relocate legacy Markdown note first")
            try:
                db.execute("DELETE FROM memories WHERE id=?",(row["id"],))
            except sqlite3.IntegrityError as error:
                if str(error)=="protected memory":
                    raise PermissionError("Protected memory or tracked export") from error
                raise
            return {"deleted":True,"physical_erasure_verified":False}


    def mark_used(self,g,memory_id,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit usage signal required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("memory.read")
            g.require("memory.write")
            db.execute("BEGIN IMMEDIATE")
            row=self.row(db,memory_id)
            if row["layer"]=="archived":
                raise ValueError("Restore memory before marking it used")
            if not db.execute("SELECT 1 FROM memory_usage WHERE memory_id=?",(row["id"],)).fetchone() and db.execute("SELECT count(*) FROM memory_usage").fetchone()[0]>=MAX_MANAGED:
                raise ValueError("Usage capacity")
            db.execute("""INSERT INTO memory_usage VALUES (?,?,1) ON CONFLICT(memory_id)
                DO UPDATE SET last_used=excluded.last_used,uses=min(memory_usage.uses+1,1000000)""",(row["id"],now()))
            return dict(db.execute("SELECT last_used,uses FROM memory_usage WHERE memory_id=?",(row["id"],)).fetchone())
