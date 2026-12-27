#!/usr/bin/env python3
"""R5a: synthetic classified sources through the existing guarded native fixture.

Imported only by the capped semantic qualification service. No real corpus,
persistent embeddings, production routes or arbitrary input transport.
"""
from contextlib import closing, contextmanager, ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from time import monotonic

import qualify_library_knowledge as storage
import qualify_library_semantic_native as native
from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_inventory import InventoryEntry
from nexus.library_knowledge_preview import SourceClaim
from nexus import library_knowledge_classification as classes
from nexus import library_knowledge_progress as ledger
from nexus import library_knowledge_reader as reader
from nexus import library_knowledge_search_batch as batch
from nexus import library_knowledge_semantic_plan as plan
from nexus import library_knowledge_semantic_worker as worker
from nexus import library_knowledge_semantic_ollama as wire
from nexus.library_quarantine_worker import worker_lease

NO=storage.NO
FACT=classes.EvidenceClass.FACT_CLAIM
FICTION=classes.EvidenceClass.FICTION
FILES=(("first.jsonl",(("related",FACT),("related2",FICTION))),
       ("second.jsonl",(("related2",FACT),("contrast",FACT),("related",FICTION))))
QUERY=native.TEXT
POLICY=Policy(frozenset(worker.ACTIONS)|{ledger.CREATE,ledger.CHECKPOINT,classes.CLASSIFY,
    "guardian.stop","guardian.resume"},frozenset(worker.APPROVALS))


def grants(guardian,sources,intent):
    scopes=worker.approval_scopes(sources,**intent)
    return dict(grants=tuple(worker.Grant(s.expected_job_sha256,storage.tokens(guardian,s))
                            for s in sources),
        selection_approval=guardian.approve(worker.SELECT_APPROVE,scopes[worker.SELECT_APPROVE]),
        inference_approval=guardian.approve(worker.INFER_APPROVE,scopes[worker.INFER_APPROVE]),
        publication_approval=guardian.approve(worker.PUBLISH_APPROVE,scopes[worker.PUBLISH_APPROVE]))


def qualifies(root,decoy,bundle,group,*,probe=native.native_probe):
    """The only corpus is generated under a fresh temporary fixture root."""
    import qualify_library_semantic_isolation as iso
    root=Path(root)
    (root/"Library").mkdir(mode=0o700)
    with storage.fixture_volume(root) as (uuid,mountpoint,volume), ExitStack() as stack:
        library=storage.open_dir(stack,volume,"Library",volume,fresh=False)
        private=storage.open_dir(stack,library,"semantic-r5a",volume,fresh=True)
        originals=storage.open_dir(stack,private,"Originals",volume,fresh=True)
        queue=storage.open_dir(stack,private,"queue",volume,fresh=True)
        security=storage.open_dir(stack,private,"security",volume,fresh=True)
        path=root/"Library"/"semantic-r5a"
        db_path=path/"queue"/"progress.sqlite"
        guardian_path=path/"security"/"guardian.sqlite"
        guardian=RuntimeGuardian(guardian_path,POLICY)
        scope=reader.Scope(uuid,mountpoint,b"Library/semantic-r5a/Originals")
        sources=[]
        original={}
        with closing(storage.connect(db_path)) as db:
            # SQLite needs a private file even when the caller's umask differs.
            os.chmod(db_path,0o600)
            ledger.initialize(db,queue)
            for name,records in FILES:
                data="".join(native.CASES["source-"+case]+"\n"
                             for case,_ in records).encode()
                info=storage.write_new(originals,name,data)
                original[name]=(data,storage.stamp(info))
                entry=InventoryEntry(scope.source_root+b"/"+name.encode(),info.st_size,
                                     info.st_mtime_ns,info.st_ino,info.st_ctime_ns)
                claim=SourceClaim(uuid,scope.source_root,entry,"jsonl",sha256(data).hexdigest(),
                                 sha256(b"NEXUS R5a synthetic eligibility only").hexdigest())
                candidate=reader.guarded_preview(guardian,scope,claim,
                    approval=guardian.approve(reader.ELIGIBILITY,scope.approval_scope(claim)),cancelled=NO)
                native.require(candidate.record_sha256==tuple(sha256(native.CASES["source-"+case].encode()).hexdigest()
                    for case,_ in records),"Fixture canonical record mismatch")
                decisions=tuple(classes.ClassDecision(i,d,label) for i,(d,(_,label)) in
                                enumerate(zip(candidate.record_sha256,records),1))
                job=ledger.plan(scope,claim,candidate,decisions)
                source=batch.Source(scope,claim,candidate,decisions,job.identity)
                ledger.guarded_create(guardian,db,queue,scope,claim,candidate,decisions,
                    expected_job_sha256=job.identity,source_approval=storage.tokens(guardian,source),
                    classification_approval=guardian.approve(classes.REVIEW,
                        classes.approval_scope(candidate,decisions)),cancelled=NO)
                progress=storage.checkpoint(guardian,db,queue,source,0)
                native.require(progress.completed==progress.total==len(records),"Incomplete synthetic source")
                sources.append(source)
        sources=tuple(sources)
        before=db_path.read_bytes()
        profile=native.fixture_item().request.profile
        result={}
        for purpose,label,count in ((classes.ReferencePurpose.FACT_CLAIMS,FACT,3),
                                   (classes.ReferencePurpose.FICTION,FICTION,2)):
            intent=dict(purpose=purpose,query=QUERY,limit=4,profile=profile)
            planned=plan.plan(sources,**intent)
            intent["expected_plan_sha256"]=planned.identity
            accepted=[]
            @contextmanager
            def admission(attempt,stop,deadline):
                if stop():
                    raise InterruptedError("Fixture revoked before admission")
                iso.wait_empty(group)
                iso.snapshot(group)
                def run(actual,inputs,stop,deadline):
                    native.require(actual==attempt and tuple(x.request.identity for x in inputs)==
                                   attempt.request_sha256,"Exact native attempt coverage changed")
                    evidence=[]
                    for item in inputs:
                        if stop() or monotonic()>=deadline:
                            raise InterruptedError("Fixture deadline or STOP")
                        case=next((key for key in ("r4a",*native.SOURCE_CASES) if native.CASES[key]==item.content),None)
                        native.require(case is not None,"Non-fixture payload denied")
                        native.require((case=="r4a")== (item.request.occurrence is None),
                                       "Fixture query/document role mismatch")
                        if item.request.occurrence is not None:
                            native.require(item.request.occurrence.evidence_class is label,
                                           "Unexpected semantic evidence class")
                        prepared=wire.prepare(item)
                        native.require(prepared.body==native.fixed_body(case),"Exact fixture wire mismatch")
                        status,raw=probe(decoy,bundle,group,stop,prepared,case=case)
                        candidate=wire.accept(item,raw,expected_wire_sha256=prepared.wire_sha256,status=status)
                        if stop():
                            raise InterruptedError("Fixture revoked before candidate acceptance")
                        accepted.append((item.request.identity,case,candidate.envelope_sha256))
                        evidence.append(candidate.evidence)
                    return worker.Response(attempt.identity,tuple(evidence))
                try:
                    yield run
                finally:
                    iso.wait_empty(group)
                    iso.snapshot(group)
            with closing(storage.connect(db_path)) as db:
                native.require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Ledger integrity failure")
                out=worker.guarded_execute_fixture(guardian,db,queue,sources,**intent,
                    **grants(guardian,sources,intent),admit_fixture=admission,cancelled=NO)
            native.require(len(accepted)==count+1 and out.ranking.eligible_occurrences==count
                           and len(out.ranking.hits)==count,"Incomplete native classification ranking")
            native.require({h.occurrence for h in out.ranking.hits}==set(planned.occurrences)
                           and all(h.occurrence.evidence_class is label for h in out.ranking.hits),
                           "Native ranking crossed evidence classes or provenance changed")
            if label is FACT:
                negative=sha256(native.CASES["source-contrast"].encode()).hexdigest()
                native.require(out.ranking.hits[-1].occurrence.record_sha256==negative
                               and out.ranking.hits[-2].score>out.ranking.hits[-1].score,
                               "Related factual claims did not outrank negative")
            result[purpose.value]=dict(attempt_sha256=out.attempt_sha256,
                plan_sha256=planned.identity,evidence_sha256=out.ranking.evidence_sha256,
                hits=[dict(job_sha256=h.occurrence.job_sha256,ordinal=h.occurrence.ordinal,
                    record_sha256=h.occurrence.record_sha256,checkpoint_sha256=h.occurrence.checkpoint_sha256,
                    vector_sha256=h.vector_sha256,score=h.score) for h in out.ranking.hits],
                responses=[dict(request_sha256=a,case=b,envelope_sha256=c) for a,b,c in accepted])
        native.require(db_path.read_bytes()==before,"Semantic fixture modified durable source checkpoints")
        with worker_lease(queue):
            pass
        for name,(data,stamp) in original.items():
            file=path/"Originals"/name
            native.require(storage.stamp(file.stat())==stamp and file.read_bytes()==data,
                           "Synthetic original changed")
        for action in (*worker.ACTIONS,*worker.APPROVALS,ledger.CREATE,ledger.CHECKPOINT):
            native.require(guardian.audit(action=action,decision="allow"),"Missing fixture audit")
        with closing(sqlite3.connect(guardian_path.as_uri()+"?mode=ro",uri=True)) as audit:
            native.require(audit.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Guardian integrity failure")
        for db_file in (db_path,guardian_path):
            native.require(not any(Path(str(db_file)+suffix).exists() for suffix in ("-wal","-shm","-journal")),
                           "Residual fixture transaction file")
            native.require(all(text.encode() not in db_file.read_bytes() for text in native.CASES.values()),
                           "Raw fixture content persisted in metadata")
        print("PASS: native class-separated provenance, unchanged durable checkpoints and originals",flush=True)
        return dict(rankings=result,production_qualified=False,review_required=True,
                    physical_ext4=False,synthetic=True)
