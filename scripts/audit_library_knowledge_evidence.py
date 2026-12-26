#!/usr/bin/env python3
"""Independent, read-only R6 synthetic evidence audit; no live DB connection."""
import argparse
from contextlib import ExitStack, closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"apps/backend"))
from nexus.library_volume_handle import pin_volume, mount_id_matches
from nexus.library_media_store import _mount
from nexus.library_quarantine_worker import worker_lease

DIR=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
NAME=re.compile(r"nexus-r6-knowledge-[0-9a-f]{32}\Z")
UUID=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
NAMES=("first.jsonl","second.jsonl")
LINES=("café trem","café","café trem trem trem","hipótese","opinião",
       "desconhecido","outro","outro","outro","outro")
CLASSES=("fact_claim","fact_claim","fiction","hypothesis","opinion","unknown",
         "unknown","unknown","unknown","unknown")
QUERY="café trem"
MAX_DB=8*1024*1024


def require(ok,label):
    if not ok:
        raise RuntimeError(label)


def digest(data):
    return sha256(data).hexdigest()


def h(value, *, sort=False):
    return digest(json.dumps(value,sort_keys=sort,separators=(",",":"),ensure_ascii=True).encode("ascii"))


def stamp(info):
    return [info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns]


def directory(stack,parent,name,volume,private=True):
    fd=os.open(name,DIR,dir_fd=parent)
    stack.callback(os.close,fd)
    _mount(fd,volume)
    info=os.fstat(fd)
    require(info.st_uid==os.getuid() and not info.st_mode&(0o077 if private else 0o022),
            "Unsafe evidence directory")
    return fd


def read_bounded(parent,name,volume,max_bytes):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=parent)
    try:
        _mount(fd,volume)
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
                and info.st_nlink==1 and not info.st_mode&0o077
                and 0<info.st_size<=max_bytes,"Unsafe evidence file")
        data=os.pread(fd,info.st_size+1,0)
        require(len(data)==info.st_size and stamp(os.fstat(fd))==stamp(info)
                and stamp(os.stat(name,dir_fd=parent,follow_symlinks=False))==stamp(info),
                "Evidence changed during read")
        return data,stamp(info)
    finally:
        os.close(fd)


def no_journal(fd,name):
    for suffix in ("-wal","-shm","-journal"):
        try:
            os.stat(name+suffix, dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:
            continue
        raise RuntimeError("Residual database journal")


def expected_job(uuid,mountpoint,name,filename,source_stamp,source_digest):
    root=f"Library/{name}/Originals".encode()
    path=root+b"/"+filename.encode()
    _,inode,size,mtime,ctime=source_stamp
    eligibility=digest(b"NEXUS synthetic eligibility fixture only")
    records=[digest(json.dumps({"text":line},ensure_ascii=False,sort_keys=True,
                              separators=(",",":")).encode()) for line in LINES]
    batch=h({"kind":"jsonl","file_digest":source_digest,"records":records},sort=True)
    preview=h({"schema":"library-knowledge-preview-v1","volume_uuid":uuid,"root_hex":root.hex(),
               "path_hex":path.hex(),"size":size,"inode":inode,"mtime_ns":mtime,"ctime_ns":ctime,
               "kind":"jsonl","source_sha256":source_digest,"eligibility_evidence_sha256":eligibility,
               "batch_sha256":batch,"record_sha256":records},sort=True)
    decisions=[[i,d,c] for i,(d,c) in enumerate(zip(records,CLASSES),1)]
    classification=h(["library-knowledge-classification-v1",preview,source_digest,batch,decisions])
    scope=h("library.knowledge.preview.v1:"+h([uuid,mountpoint,root.hex(),path.hex(),
                    size,inode,mtime,ctime,"jsonl",source_digest,eligibility,"library-knowledge-preview-v1"]))
    ident=h(["library-knowledge-ledger-v1",scope,classification,8])
    previous=ident
    checkpoints=[]
    for i,d,c in decisions:
        previous=h(["library-knowledge-checkpoint-v1",ident,previous,i,d,c])
        checkpoints.append((ident,i,d,c,previous))
    return (ident,scope,preview,source_digest,batch,classification,10,10),checkpoints


def audit_databases(ledger_data,guardian_data,expected_rows,expected_checkpoints):
    # Deserialize only the bounded, exact file bytes. No live on-disk SQLite
    # connection, recovery, journal creation, or Guardian audit writes.
    for raw,kind in ((ledger_data,"ledger"),(guardian_data,"guardian")):
        with closing(sqlite3.connect(":memory:")) as db:
            require(hasattr(db,"deserialize"),"Python SQLite deserialize support unavailable")
            db.deserialize(raw)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite integrity failure")
            if kind=="ledger":
                require(db.execute("PRAGMA user_version").fetchone()==(1,),"Ledger version mismatch")
                require(db.execute("SELECT name FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' ORDER BY name").fetchall()
                        ==[("knowledge_library_checkpoints",),("knowledge_library_jobs",)],"Ledger schema mismatch")
                require(db.execute("SELECT * FROM knowledge_library_jobs ORDER BY identity").fetchall()
                        ==sorted(expected_rows),"Exact job ledger mismatch")
                require(db.execute("SELECT * FROM knowledge_library_checkpoints ORDER BY identity,ordinal").fetchall()
                        ==sorted(expected_checkpoints),"Exact checkpoint ledger mismatch")
            else:
                require(db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchall()==[(0,)],
                        "Guardian final state mismatch")
                allowed={row[0] for row in db.execute("SELECT DISTINCT action FROM guardian_audit WHERE decision='allow'")}
                required={"library.knowledge.source.eligibility.approve","library.knowledge.classification.review.approve",
                    "library.knowledge.job.checkpoint","library.knowledge.search.approve",
                    "library.knowledge.search.batch.approve","library.knowledge.reference.approve",
                    "guardian.stop","guardian.resume"}
                require(required<=allowed,"Guardian audit incomplete")


def audit(volume,uuid,mountpoint,name,*,physical=True):
    require(NAME.fullmatch(name) is not None,"Invalid exact synthetic fixture name")
    with ExitStack() as stack:
        library=directory(stack,volume,"Library",volume,private=False)
        root=directory(stack,library,name,volume)
        original=directory(stack,root,"Originals",volume)
        queue=directory(stack,root,"queue",volume)
        security=directory(stack,root,"security",volume)
        stack.enter_context(worker_lease(queue))
        snapshots=[]
        def read(fd,filename,max_bytes):
            raw,info=read_bounded(fd,filename,volume,max_bytes)
            snapshots.append((fd,filename,max_bytes,digest(raw),info))
            return raw,info
        evidence_raw,_=read(root,"evidence.json",65536)
        evidence=json.loads(evidence_raw)
        require(evidence["schema"]=="library-knowledge-r6-v1" and evidence["synthetic"] is True
                and evidence["physical_ext4"] is physical and evidence["volume_uuid"]==uuid
                and evidence["production_qualified"] is False and evidence["review_required"] is True,
                "Evidence profile mismatch")
        no_journal(queue,"progress.sqlite")
        no_journal(security,"guardian.sqlite")
        ledger_data,_=read(queue,"progress.sqlite",MAX_DB)
        guardian_data,_=read(security,"guardian.sqlite",MAX_DB)
        require(digest(ledger_data)==evidence["ledger_sha256"] and digest(guardian_data)==evidence["guardian_sha256"],
                "Evidence database hash mismatch")
        require(QUERY.encode() not in ledger_data and QUERY.encode() not in guardian_data,"Query persisted")
        rows,checkpoints,sources,jobs,intents,hits=[],[],[],[],[],[]
        fixture="".join(json.dumps({"text":line},ensure_ascii=False)+"\n" for line in LINES).encode()
        for filename in NAMES:
            raw,info=read(original,filename,4096)
            require(raw==fixture,"Synthetic original bytes mismatch")
            source_digest=digest(raw)
            row,chain=expected_job(uuid,mountpoint,name,filename,info,source_digest)
            rows.append(row)
            checkpoints.extend(chain)
            sources.append({"filename":filename,"source_sha256":source_digest,"stamp":info})
            jobs.append({"job_sha256":row[0],"preview_sha256":row[2],"classification_sha256":row[5],
                         "checkpoint_sha256":[r[4] for r in chain]})
            intents.append((row[0],"library.knowledge.search.v1:"+h([row[0],chain[-1][4],
                      "fact_claims",QUERY,4,"lexical-nfkc-casefold-v1"])))
            for r in chain[:2]:
                hits.append({"job_sha256":r[0],"ordinal":r[1],"record_sha256":r[2],"checkpoint_sha256":r[4]})
        hits.sort(key=lambda r:(r["ordinal"],r["job_sha256"]))
        selection=h(["library-knowledge-search-batch-v1",[intent for _,intent in sorted(intents)]])
        require(evidence["sources"]==sources and evidence["jobs"]==jobs
                and evidence["selection_sha256"]==selection and evidence["hits"]==hits,
                "Manifest provenance or rank mismatch")
        audit_databases(ledger_data,guardian_data,rows,checkpoints)
        for fd,filename,max_bytes,expected_hash,info in snapshots:
            raw,current=read_bounded(fd,filename,volume,max_bytes)
            require(digest(raw)==expected_hash and current==info,"Evidence changed after validation")
        no_journal(queue,"progress.sqlite")
        no_journal(security,"guardian.sqlite")
        if physical:
            require(mount_id_matches(volume,Path(mountpoint)),"Physical mount changed")
        print("PASS: originals, independent job/20 checkpoint identities, ranking, DB hashes and Guardian audit")
        print("EVIDENCE SHA-256:",digest(evidence_raw))
        return digest(evidence_raw)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",required=True)
    parser.add_argument("--expected-uuid",required=True)
    parser.add_argument("--fixture-name",required=True)
    args=parser.parse_args()
    require(os.geteuid()!=0,"Run as normal Launcher user")
    require(UUID.fullmatch(args.expected_uuid) is not None,"Explicit UUID required")
    path=Path(args.data_dir)
    require(path.is_absolute() and path.resolve(strict=True)==path and path!=Path("/"),"Exact physical mount required")
    mount=json.loads(subprocess.check_output(["/usr/bin/findmnt","--json","--mountpoint",str(path),
                     "--output","TARGET,UUID,FSTYPE"],text=True,timeout=5))["filesystems"]
    require(mount==[{"target":str(path),"uuid":args.expected_uuid,"fstype":"ext4"}],"Physical ext4 mismatch")
    with pin_volume(args.expected_uuid,str(path)) as fd:
        audit(fd,args.expected_uuid,str(path),args.fixture_name)
    print("=== V1.2.7 R7 PHYSICAL EVIDENCE PASS ===")


if __name__=="__main__":
    main()
