"""Local, explicitly reviewed model profiles and deterministic routing advice."""
from contextlib import closing
import json
import re
import sqlite3
from datetime import datetime, timezone
from nexus.schema_objects import initialize_domain
from nexus.resources import admission_ram

TASKS=("chat","planning","coding","reasoning","embedding","vision")
MAX_PROFILES=100
MIB=1024*1024
DIGEST=re.compile(r"(?:sha256:)?[0-9a-f]{64}\Z")
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}\Z")


def identity(name,digest):
    if not isinstance(name,str) or not NAME.fullmatch(name) or ".." in name or "://" in name or not isinstance(digest,str) or not DIGEST.fullmatch(digest):
        raise ValueError("Invalid model identity")
    return name+"@"+digest.removeprefix("sha256:")


def integer(value,low,high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError("Invalid integer")
    return value


def validate_profile(profile):
    fields={"name","digest","tasks","context_tokens","quantization","device","ram_mib","vram_mib","quality","latency"}
    if not isinstance(profile,dict) or set(profile)!=fields:
        raise ValueError("Invalid profile contract")
    identity(profile["name"],profile["digest"])
    tasks=profile["tasks"]
    if not isinstance(tasks,list) or not 1<=len(tasks)<=len(TASKS) or any(not isinstance(t,str) or t not in TASKS for t in tasks) or len(set(tasks))!=len(tasks):
        raise ValueError("Invalid capabilities")
    if not isinstance(profile["quantization"],str) or not profile["quantization"].strip() or len(profile["quantization"])>40:
        raise ValueError("Quantization label required")
    if profile["device"] not in ("cpu","gpu"):
        raise ValueError("Invalid device")
    integer(profile["context_tokens"],256,1048576)
    integer(profile["ram_mib"],128,1048576)
    integer(profile["vram_mib"],0,1048576)
    if (profile["device"]=="cpu") != (profile["vram_mib"]==0):
        raise ValueError("Incompatible device estimate")
    integer(profile["quality"],0,5)
    integer(profile["latency"],0,5)
    return dict(profile,digest=profile["digest"].removeprefix("sha256:"))


def hardware_budget(resources,gpus, *, reserve_ram_mib=512):
    reserve = max(512, integer(reserve_ram_mib, 0, 32768))
    ram=admission_ram(resources)
    available=ram.get("available") if isinstance(ram,dict) else None
    total=ram.get("total") if isinstance(ram,dict) else None
    valid=type(available) is int and available>=0 and (total is None or (type(total) is int and 0<=available<=total))
    ram_mib=max(0,available//MIB-reserve) if valid else None
    free=[]
    for gpu in gpus:
        if not isinstance(gpu,dict):
            continue
        total,used=gpu.get("total_mib"),gpu.get("used_mib")
        if type(total) is int and type(used) is int and total>0 and 0<=used<=total:
            free.append(max(0,total-used-256))
    return {"ram_mib":ram_mib,"vram_mib":max(free) if free else None}


def resource_rejection(profile, budget):
    """Use the same reviewed resource-fit contract for routing and launch."""
    if budget["ram_mib"] is None or profile["ram_mib"] > budget["ram_mib"]:
        return "ram"
    if profile["device"] == "gpu" and (budget["vram_mib"] is None or profile["vram_mib"] > budget["vram_mib"]):
        return "vram"
    return None


def route(profiles,installed,budget,task,context_tokens,preference):
    if task not in TASKS or preference not in ("balanced","quality","speed"):
        raise ValueError("Invalid routing request")
    integer(context_tokens,1,1048576)
    available={identity(row["name"],row["digest"]):row for row in installed}
    if len({row["name"] for row in installed})!=len(installed):
        raise ValueError("Ambiguous installed model names")
    admitted=[]
    rejected=[]
    for raw in profiles:
        profile=validate_profile(raw)
        ident=identity(profile["name"],profile["digest"])
        reason=None
        remote=available.get(ident)
        if remote is None:
            reason="not_installed_or_digest_changed"
        elif task not in profile["tasks"]:
            reason="capability"
        elif context_tokens>profile["context_tokens"]:
            reason="context"
        else:
            reason=resource_rejection(profile,budget)
        if reason:
            rejected.append({"identity":ident,"reason":reason})
            continue
        q,l=profile["quality"],profile["latency"]
        score=3*q+l if preference=="quality" else q+3*l if preference=="speed" else q+l
        admitted.append({"identity":ident,"profile":profile,"score":score})
    admitted.sort(key=lambda row:(-row["score"],row["profile"]["ram_mib"],row["identity"]))
    return {"selected":admitted[0] if admitted else None,"alternatives":admitted[1:4],
            "rejected":rejected,"budget":budget,"task":task,"context_tokens":context_tokens,
            "preference":preference,"estimates_only":True,"automatic_execution":False}


class ModelCatalog:
    def __init__(self,path,provider="ollama"):
        if provider not in ("ollama","llamacpp","localai"):
            raise ValueError("Unknown catalog provider")
        self.path=path
        suffix="" if provider=="ollama" else "_"+provider
        self.profiles_table="model_profiles"+suffix
        self.revisions_table="model_profile_revisions"+suffix
        with closing(self.connect()) as db,db:
            initialize_domain(db, "model_router")
            if provider != "ollama":
                initialize_domain(db, "model_router_alternates")

    def connect(self):
        db=sqlite3.connect(self.path.absolute().as_uri()+"?mode=rw",uri=True,timeout=0.5)
        db.row_factory=sqlite3.Row
        return db

    def list(self,g):
        with g.lock,closing(self.connect()) as db:
            g.require("models.read")
            return [dict(identity=row["identity"],profile=json.loads(row["profile"]),revision=row["revision"],updated_at=row["updated_at"])
                    for row in db.execute(f"SELECT * FROM {self.profiles_table} ORDER BY identity")]

    def revisions(self,g):
        with g.lock,closing(self.connect()) as db:
            g.require("models.read")
            return {r["identity"]:r["revision"] for r in db.execute(f"SELECT * FROM {self.revisions_table}")}

    def save(self,g,profile,installed,expected_revision,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit profile review required")
        profile=validate_profile(profile)
        integer(expected_revision,0,2147483646)
        ident=identity(profile["name"],profile["digest"])
        if len({row["name"] for row in installed})!=len(installed):
            raise ValueError("Ambiguous installed model names")
        if ident not in {identity(row["name"],row["digest"]) for row in installed}:
            raise ValueError("Exact installed model required")
        with g.lock,closing(self.connect()) as db,db:
            g.require("models.read")
            g.require("models.configure")
            db.execute("BEGIN IMMEDIATE")
            current=db.execute(f"SELECT revision FROM {self.profiles_table} WHERE identity=?",(ident,)).fetchone()
            # Retain revision tombstones so deletion/recreation cannot reuse a stale revision.
            last=db.execute(f"SELECT revision FROM {self.revisions_table} WHERE identity=?",(ident,)).fetchone()
            revision=max(current["revision"] if current else 0,last["revision"] if last else 0)
            if revision!=expected_revision:
                raise ValueError("Stale profile")
            if current is None and db.execute(f"SELECT count(*) FROM {self.profiles_table}").fetchone()[0]>=MAX_PROFILES:
                raise ValueError("Catalog capacity")
            if last is None and db.execute(f"SELECT count(*) FROM {self.revisions_table}").fetchone()[0]>=500:
                raise ValueError("Revision identity capacity")
            updated=datetime.now(timezone.utc).isoformat()
            db.execute(f"INSERT INTO {self.revisions_table} VALUES (?,?) ON CONFLICT(identity) DO UPDATE SET revision=excluded.revision",(ident,expected_revision+1))
            db.execute(f"""INSERT INTO {self.profiles_table} VALUES (?,?,?,?)
                ON CONFLICT(identity) DO UPDATE SET profile=excluded.profile,revision=excluded.revision,updated_at=excluded.updated_at""",
                (ident,json.dumps(profile,ensure_ascii=False),expected_revision+1,updated))
            return {"identity":ident,"profile":profile,"revision":expected_revision+1,"updated_at":updated}

    def remove(self,g,name,digest,expected_revision,confirmed):
        if confirmed is not True:
            raise PermissionError("Explicit profile removal required")
        integer(expected_revision,1,2147483646)
        with g.lock,closing(self.connect()) as db,db:
            g.require("models.configure")
            db.execute("BEGIN IMMEDIATE")
            ident=identity(name,digest)
            if not db.execute(f"DELETE FROM {self.profiles_table} WHERE identity=? AND revision=?",
                              (ident,expected_revision)).rowcount:
                raise ValueError("Missing or stale profile")
            db.execute(f"INSERT INTO {self.revisions_table} VALUES (?,?) ON CONFLICT(identity) DO UPDATE SET revision=excluded.revision",(ident,expected_revision+1))
            return {"removed":True,"model_uninstalled":False,"last_revision":expected_revision+1}
