#!/usr/bin/env python3
"""Read-only audit of retained R6 system-ext4 synthetic evidence.

No native inference, Guardian instance, DB migration or production volume grant.
The external digest must come from the completed qualification log.
"""
import argparse
from contextlib import ExitStack, closing
from math import isfinite
import json
import os
from pathlib import Path
import pwd
import re
import sqlite3
import stat

from audit_library_knowledge_evidence import (
    DIR, MAX_DB, directory, read_bounded, no_journal, digest, h, require, stamp)
from nexus.library_quarantine_worker import worker_lease

MODEL="nomic-embed-text:latest"
MANIFEST="0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f"
ENGINE="92e85c8012ef899c95982303044976c131c238a85374e587c1b75dd4008b5af3"
PROFILE=["ollama",MODEL,MANIFEST,2048,768]
QUERY="search_query: Como cultivar tomates em uma horta?"
TEXTS={
    "related":"search_document: Para produzir frutos do tomateiro, use terra fértil, boa luz solar e irrigação regular.",
    "related2":"search_document: O cultivo de tomateiros exige solo bem drenado, regas regulares e exposição ao sol.",
    "contrast":"search_document: A troca de um pneu de bicicleta exige uma câmara de ar e ferramentas adequadas.",
}
FILES={
    "first.jsonl":(("related","fact_claim"),("related2","fiction")),
    "second.jsonl":(("related2","fact_claim"),("contrast","fact_claim"),("related","fiction")),
}
NAME=re.compile(r"nexus-r6-semantic-[0-9a-f]{32}\Z")
ROOT=re.compile(r"nexus-r6-ssd-[a-z0-9_]{8}\Z")
HASH=re.compile(r"[0-9a-f]{64}\Z")
APPROVALS=("library.knowledge.semantic.selection.approve",
           "library.knowledge.semantic.inference.fixture.approve",
           "library.knowledge.semantic.result.fixture.approve")
REQUIRED=set(APPROVALS)|{
    "library.knowledge.source.eligibility.approve","library.knowledge.classification.review.approve",
    "library.knowledge.job.create","library.knowledge.job.checkpoint","library.knowledge.job.inspect",
    "library.knowledge.semantic.execute.fixture","library.knowledge.semantic.result.fixture",
    "library.knowledge.source.read","library.knowledge.preview","models.read","models.embed","resources.read",
}


def canonical(case):
    return json.dumps({"text":TEXTS[case]},sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()


def fixture_bytes(filename):
    return b"".join(canonical(case)+b"\n" for case,_ in FILES[filename])


def checked_hash(value):
    require(type(value) is str and HASH.fullmatch(value) is not None,"Invalid evidence digest")
    return value


def expected_job(mountpoint,name,filename,original_stamp):
    # Independently reconstruct the fixed source, source claim, canonical
    # preview, classification, job and entire checkpoint chain.
    uuid="fixture-volume"
    root=f"Library/{name}/Originals".encode()
    path=root+b"/"+filename.encode()
    _,inode,size,mtime,ctime=original_stamp
    source=digest(fixture_bytes(filename))
    eligibility=digest(b"NEXUS R5a synthetic eligibility only")
    records=[digest(canonical(case)) for case,_ in FILES[filename]]
    batch=h({"kind":"jsonl","file_digest":source,"records":records},sort=True)
    preview=h({"schema":"library-knowledge-preview-v1","volume_uuid":uuid,"root_hex":root.hex(),
        "path_hex":path.hex(),"size":size,"inode":inode,"mtime_ns":mtime,"ctime_ns":ctime,
        "kind":"jsonl","source_sha256":source,"eligibility_evidence_sha256":eligibility,
        "batch_sha256":batch,"record_sha256":records},sort=True)
    decisions=[[i,d,label] for i,(d,(_,label)) in enumerate(zip(records,FILES[filename]),1)]
    classification=h(["library-knowledge-classification-v1",preview,source,batch,decisions])
    scope=h("library.knowledge.preview.v1:"+h([uuid,mountpoint,root.hex(),path.hex(),
        size,inode,mtime,ctime,"jsonl",source,eligibility,"library-knowledge-preview-v1"]))
    job=h(["library-knowledge-ledger-v1",scope,classification,8])
    chain=[]
    previous=job
    for i,d,label in decisions:
        previous=h(["library-knowledge-checkpoint-v1",job,previous,i,d,label])
        chain.append((job,i,d,label,previous))
    return (job,scope,preview,source,batch,classification,len(records),len(records)),chain


def validate_rankings(evidence,rows,chains):
    ranks=evidence["rankings"]
    require(set(ranks)=={"fact_claims","fiction"},"Unexpected ranking purposes")
    cases={digest(canonical(case)):"source-"+case for case in TEXTS}
    attempts=[]
    request_ids={}
    for purpose,label,count in (("fact_claims","fact_claim",3),("fiction","fiction",2)):
        rank=ranks[purpose]
        require(set(rank)=={"attempt_sha256","evidence_sha256","plan_sha256","hits","responses"},
                "Unexpected ranking fields")
        attempts.append(checked_hash(rank["attempt_sha256"]))
        checked_hash(rank["evidence_sha256"])
        intents=[]
        occurrences=[]
        for job in sorted(row[0] for row in rows):
            chain=chains[job]
            intents.append("library.knowledge.search.v1:"+h(
                [job,chain[-1][4],purpose,QUERY,4,"lexical-nfkc-casefold-v1"]))
            occurrences.extend([j,i,d,cp,c] for j,i,d,c,cp in chain if c==label)
        selection=h(["library-knowledge-search-batch-v1",intents])
        plan=h(["library-knowledge-semantic-plan-v1",selection,PROFILE,"cosine-exact-v1",purpose,4,occurrences])
        require(rank["plan_sha256"]==plan and len(occurrences)==count,"Exact semantic plan mismatch")
        req=[(h(["library-semantic-embedding-request-v1",plan,PROFILE,digest(QUERY.encode()),["query"]]),"r4a")]
        for occurrence in occurrences:
            req.append((h(["library-semantic-embedding-request-v1",plan,PROFILE,occurrence[2],
                           ["record",*occurrence]]),cases[occurrence[2]]))
        request_ids[purpose]=[r[0] for r in req]
        responses=rank["responses"]
        require(type(responses) is list and len(responses)==len(req),"Response coverage mismatch")
        for response,(identity,case) in zip(responses,req):
            require(set(response)=={"request_sha256","case","envelope_sha256"}
                and response["request_sha256"]==identity and response["case"]==case,"Exact response binding mismatch")
            checked_hash(response["envelope_sha256"])
        hits=rank["hits"]
        require(type(hits) is list and len(hits)==count,"Hit coverage mismatch")
        seen=[]
        for hit in hits:
            require(set(hit)=={"job_sha256","ordinal","record_sha256","checkpoint_sha256","vector_sha256","score"},
                    "Unexpected hit fields")
            require(type(hit["ordinal"]) is int,"Invalid ordinal")
            seen.append([hit[k] for k in ("job_sha256","ordinal","record_sha256","checkpoint_sha256")]+[label])
            checked_hash(hit["vector_sha256"])
            score=hit["score"]
            require(type(score) in (int,float) and isfinite(score) and -1<=score<=1,"Invalid similarity claim")
        require(sorted(seen)==sorted(occurrences),"Class-separated hit identity mismatch")
        require(hits==sorted(hits,key=lambda x:(-x["score"],x["job_sha256"],x["ordinal"])),"Hit order mismatch")
        if purpose=="fact_claims":
            require(hits[-1]["record_sha256"]==digest(canonical("contrast"))
                    and hits[-2]["score"]>hits[-1]["score"],"Negative ranking control failed")
    require(len(set(attempts))==2,"Classification attempts reused")
    return attempts,request_ids


def validate_challenge(evidence,mode,attempts,requests):
    flags=evidence[mode]
    require(("crash" if mode=="challenge" else "challenge") not in evidence,"Mixed fixture modes")
    require(flags["fresh_attempt_sha256"]==attempts[0]
            and flags["sent_request_sha256"]==requests["fact_claims"][1],"Exact challenge request mismatch")
    if mode=="challenge":
        require(type(flags["accepted_before_stop"]) is int and flags["accepted_before_stop"]==1
                and all(flags[k] is True for k in ("busy_lease_denied","replay_denied","stop_no_result",
                                                  "drift_no_result","drift_bytes_preserved")),"STOP/drift claims incomplete")
        ids=[checked_hash(flags[k]) for k in ("stopped_attempt_sha256","drift_attempt_sha256")]
    else:
        require(type(flags["accepted_before_crash"]) is int and flags["accepted_before_crash"]==0
                and all(flags[k] is True for k in ("controller_sigkill","native_pidfd_exited","descendants_collected",
                    "ledger_unchanged","lease_released","prior_instance_grants_denied","child_approval_audit")),
                    "Crash recovery claims incomplete")
        n=flags["cleanup_seconds"]
        require(type(n) in (int,float) and isfinite(n) and 0<=n<=10,"Cleanup duration out of bounds")
        ids=[checked_hash(flags["crashed_attempt_sha256"])]
    require(len(set(ids+attempts))==len(ids+attempts),"Challenge attempt identity reused")


def audit_databases(ledger,guardian,rows,chains,mode):
    for raw,kind in ((ledger,"ledger"),(guardian,"guardian")):
        require(all(text not in raw for text in [QUERY.encode(),*(canonical(c) for c in TEXTS)]),"Raw fixture text persisted")
        with closing(sqlite3.connect(":memory:")) as db:
            require(hasattr(db,"deserialize"),"SQLite deserialize unavailable")
            db.deserialize(raw)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite integrity failure")
            if kind=="ledger":
                require(db.execute("PRAGMA user_version").fetchone()==(1,),"Ledger version mismatch")
                require(db.execute("SELECT name FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' ORDER BY name").fetchall()
                    ==[("knowledge_library_checkpoints",),("knowledge_library_jobs",)],"Ledger schema mismatch")
                require(db.execute("SELECT * FROM knowledge_library_jobs ORDER BY identity").fetchall()==sorted(rows),
                        "Exact job ledger mismatch")
                require(db.execute("SELECT * FROM knowledge_library_checkpoints ORDER BY identity,ordinal").fetchall()
                    ==sorted(row for chain in chains.values() for row in chain),"Exact checkpoint chain mismatch")
            else:
                require(db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchall()==[(0,)],
                        "Guardian final state mismatch")
                events=db.execute("SELECT action,decision FROM guardian_audit ORDER BY id").fetchall()
                allowed={a for a,d in events if d=="allow"}
                # RuntimeGuardian records an unconsumed/invalid approval as
                # approval_required, not necessarily literal deny. These
                # rows attest authorization checks, not result publication.
                expected_consumed=4 if mode=="challenge" else 3
                require(REQUIRED<=allowed and all(events.count((a,"approved"))==4
                        and events.count((a,"allow"))==expected_consumed for a in APPROVALS)
                        and events.count((APPROVALS[0],"approval_required"))==1,
                        "Guardian approval audit incomplete")
                control=[a for a,d in events if d=="allow" and a in ("guardian.stop","guardian.resume")]
                require(control==(["guardian.stop","guardian.resume"] if mode=="challenge" else []),
                        "Guardian stop and resume audit mismatch")


def validate_manifest(evidence,mountpoint,name,mode,uuid,observed):
    require(evidence["schema"]=="library-semantic-r6-system-fixture-v1" and evidence["fixture_name"]==name
          and evidence["mode"]==mode and evidence["system_filesystem_uuid"]==uuid
          and evidence["volume_uuid"]=="fixture-volume" and evidence["model"]==MODEL
          and evidence["engine_sha256"]==ENGINE and evidence["manifest_sha256"]==MANIFEST
          and evidence["dimensions"]==768,"Evidence identity mismatch")
    require(all(evidence[k] is True for k in ("synthetic","review_required","system_ext4_fixture",
                    "volume_discovery_substituted","service_completion_required"))
            and evidence["physical_ext4"] is False and evidence["production_qualified"] is False,"Profile mismatch")
    require(evidence["sources"]==observed,"Retained source evidence changed")
    rows,chains=[],{}
    for source in observed:
        filename=source["filename"]
        info=source["stamp"]
        if mode=="challenge" and filename=="first.jsonl":
            initial=evidence["challenge"]["drift_original_stamp"]
            require(type(initial) is list and len(initial)==5 and initial[:4]==info[:4]
                and initial[-1]!=info[-1] and evidence["challenge"]["drift_final_stamp"]==info,"Exact synthetic drift mismatch")
            info=initial
        row,chain=expected_job(mountpoint,name,filename,info)
        rows.append(row)
        chains[row[0]]=chain
    attempts,requests=validate_rankings(evidence,rows,chains)
    validate_challenge(evidence,mode,attempts,requests)
    return rows,chains


def audit(volume,mountpoint,name,mode,uuid,expected_digest,*,recheck):
    require(NAME.fullmatch(name) is not None and mode in ("challenge","crash"),"Invalid fixture identity")
    checked_hash(expected_digest)
    with ExitStack() as stack:
        library=directory(stack,volume,"Library",volume)
        root=directory(stack,library,name,volume)
        originals=directory(stack,root,"Originals",volume)
        queue=directory(stack,root,"queue",volume)
        security=directory(stack,root,"security",volume)
        stack.enter_context(worker_lease(queue))
        def visible_tree():
            recheck()
            with ExitStack() as check:
                lib=directory(check,volume,"Library",volume)
                leaf=directory(check,lib,name,volume)
                dirs=(lib,leaf,*(directory(check,leaf,n,volume) for n in ("Originals","queue","security")))
                for current,pinned in zip(dirs,(library,root,originals,queue,security)):
                    a,b=os.fstat(current),os.fstat(pinned)
                    require((a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),"Retained evidence directory changed")
        snapshots=[]
        def read(fd,filename,limit):
            raw,info=read_bounded(fd,filename,volume,limit)
            snapshots.append((fd,filename,limit,digest(raw),info))
            return raw,info
        visible_tree()
        raw,_=read(root,"evidence.json",65536)
        require(digest(raw)==expected_digest,"Manifest differs from completed service log")
        ev=json.loads(raw)
        require(json.dumps(ev,sort_keys=True,separators=(",",":"),allow_nan=False).encode()==raw,
                "Noncanonical evidence")
        no_journal(queue,"progress.sqlite")
        no_journal(security,"guardian.sqlite")
        require("guardian.sqlite.guardian-stop" not in os.listdir(security),"Residual Guardian stop marker")
        ledger,_=read(queue,"progress.sqlite",MAX_DB)
        guardian,_=read(security,"guardian.sqlite",MAX_DB)
        require(digest(ledger)==ev["ledger_sha256"] and digest(guardian)==ev["guardian_sha256"],"DB digest mismatch")
        observed=[]
        for filename in FILES:
            data,info=read(originals,filename,4096)
            require(data==fixture_bytes(filename),"Fixed synthetic bytes changed")
            observed.append(dict(filename=filename,source_sha256=digest(data),stamp=info))
        rows,chains=validate_manifest(ev,mountpoint,name,mode,uuid,observed)
        audit_databases(ledger,guardian,rows,chains,mode)
        for fd,filename,limit,expected,info in snapshots:
            data,current=read_bounded(fd,filename,volume,limit)
            require(digest(data)==expected and current==info,"Evidence changed during audit")
        no_journal(queue,"progress.sqlite")
        no_journal(security,"guardian.sqlite")
        visible_tree()
        print("PASS: two exact source jobs, five checkpoint identities, two class-separated plans and request chains")
        print("PASS: SQLite integrity, original stamps, Guardian audit, exact manifest digest and released lease")
        print("NOTE: vector bytes absent; similarity scores are recorded claims, not independently recomputed")
        print("EVIDENCE SHA-256:",expected_digest)
        return expected_digest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--expected-sha256",required=True)
    parser.add_argument("--system-ext4-uuid",required=True)
    parser.add_argument("--mode",choices=("challenge","crash"),required=True)
    args=parser.parse_args()
    require(os.getuid()!=0,"Run as normal Launcher user")
    path=args.evidence
    require(path.is_absolute() and path.resolve(strict=True)==path and path.name=="evidence.json"
            and path.parent.parent.name=="Library" and NAME.fullmatch(path.parent.name) is not None,
            "Exact retained system fixture path required")
    root=path.parents[2]
    home=Path(pwd.getpwuid(os.getuid()).pw_dir)
    require(root.parent==home and ROOT.fullmatch(root.name) is not None
        and stat.S_IMODE(root.stat().st_mode)==0o700,"Expected private account fixture root")
    from qualify_library_semantic_sources import system_target
    identity=system_target(root,args.system_ext4_uuid)
    fd=os.open(root,DIR)
    try:
        def recheck():
            require(system_target(root,args.system_ext4_uuid)==identity
                   and (os.fstat(fd).st_dev,os.fstat(fd).st_ino)==identity,"System fixture identity changed")
        audit(fd,str(root),path.parent.name,args.mode,args.system_ext4_uuid,args.expected_sha256,recheck=recheck)
    finally:
        os.close(fd)
    print("=== V1.2.8 R7 SYSTEM EVIDENCE AUDIT PASS (NOT LIBRARY VOLUME) ===")


if __name__=="__main__":
    main()
