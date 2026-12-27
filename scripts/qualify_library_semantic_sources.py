#!/usr/bin/env python3
"""R5a: synthetic classified sources through the existing guarded native fixture.

Imported only by the capped semantic qualification service. No real corpus,
persistent embeddings, production routes or arbitrary input transport.
"""
from contextlib import closing, contextmanager, ExitStack
from hashlib import sha256
import json
import os
import pwd
import re
import subprocess
import tempfile
from pathlib import Path
import sqlite3
import stat
from time import monotonic
from uuid import uuid4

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
from nexus import library_knowledge_semantic_rank as ranker
from nexus import library_knowledge_semantic_worker as worker
from nexus import library_knowledge_semantic_ollama as wire
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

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


SYSTEM_PREFIX="nexus-r6-ssd-"


def system_target(path,expected_uuid):
    """Explicit system ext4 filesystem evidence, never a library volume grant."""
    path=Path(path)
    native.require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
                                expected_uuid or "") is not None,"Exact system ext4 UUID required")
    native.require(path.is_absolute() and path!=Path("/") and path.resolve(strict=True)==path,
                   "Canonical private system fixture path required")
    rows=json.loads(subprocess.check_output(["/usr/bin/findmnt","--json","--target",str(path),
        "--output","TARGET,UUID,FSTYPE,OPTIONS"],text=True,timeout=5))["filesystems"]
    native.require(len(rows)==1 and rows[0]["target"]=="/" and rows[0]["uuid"]==expected_uuid
        and rows[0]["fstype"]=="ext4" and "rw" in rows[0]["options"].split(","),
        "Expected writable system ext4 filesystem and exact UUID")
    device=(Path("/dev/disk/by-uuid")/expected_uuid).stat()
    root=os.stat("/")
    current=path.stat()
    native.require(stat.S_ISBLK(device.st_mode) and device.st_rdev==root.st_dev==current.st_dev
        and stat.S_ISDIR(current.st_mode) and current.st_uid==os.getuid()
        and not current.st_mode&0o022,"System filesystem or directory identity mismatch")
    with ExitStack() as stack:
        base_fd=os.open("/",storage.DIR)
        stack.callback(os.close,base_fd)
        fd=os.open(path,storage.DIR)
        stack.callback(os.close,fd)
        storage._mount(fd,base_fd)
        native.require(storage.mount_id_matches(base_fd,Path("/"))
                       and storage.stamp(os.fstat(fd))==storage.stamp(current),
                       "System fixture mount or directory changed")
        fs=os.fstatvfs(fd)
        native.require(not fs.f_flag&os.ST_RDONLY and fs.f_frsize>0
            and fs.f_bavail*fs.f_frsize>=1024**3,"Need at least 1GiB available on writable system ext4")
    return current.st_dev,current.st_ino


def system_root(expected_uuid):
    """Allocate only a new private sibling in the account home; retain evidence."""
    home=Path(pwd.getpwuid(os.getuid()).pw_dir)
    native.require(os.getuid()!=0,"Run system fixture as normal user")
    system_target(home,expected_uuid)
    root=Path(tempfile.mkdtemp(prefix=SYSTEM_PREFIX,dir=home))
    system_target(root,expected_uuid)
    print("SYSTEM EXT4 SYNTHETIC ROOT:",root,flush=True)
    return root


@contextmanager
def source_volume(root,physical_uuid):
    if physical_uuid is None:
        (root/"Library").mkdir(mode=0o700)
        with storage.fixture_volume(root) as pinned:
            yield pinned
    else:
        uuid,mountpoint=storage.physical_target(root,physical_uuid)
        with storage.pin_volume(uuid,mountpoint) as fd:
            native.require(storage.mount_id_matches(fd,root),"Physical mount identity changed")
            yield uuid,mountpoint,fd


def durable_digest(directory,filename):
    """Read/fsync only a newly created private single-link known fixture file."""
    fd=os.open(filename,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=directory)
    try:
        info=os.fstat(fd)
        native.require(stat.S_ISREG(info.st_mode) and info.st_nlink==1
                       and info.st_uid==os.getuid() and info.st_size<=4*1024*1024
                       and info.st_dev==os.fstat(directory).st_dev,
                       "Unsafe retained fixture file")
        data=os.pread(fd,info.st_size+1,0)
        os.fsync(fd)
        native.require(len(data)==info.st_size and storage.stamp(os.fstat(fd))==storage.stamp(info)
                       and storage.stamp(os.stat(filename,dir_fd=directory,follow_symlinks=False))==storage.stamp(info),
                       "Retained fixture file changed")
        return sha256(data).hexdigest()
    finally:
        os.close(fd)


def qualifies(root,decoy,bundle,group,*,probe=native.native_probe,challenge=False,crash=False,
              physical_uuid=None,system_uuid=None):
    """Only generated fixed sources, in an isolated temporary or explicit ext4 leaf."""
    import qualify_library_semantic_isolation as iso
    root=Path(root)
    physical=physical_uuid is not None
    system=system_uuid is not None
    retained=physical or system
    native.require(not (physical and system),"Physical and system fixture modes are exclusive")
    if system:
        home=Path(pwd.getpwuid(os.getuid()).pw_dir)
        native.require(root.parent==home and root.name.startswith(SYSTEM_PREFIX)
                       and root.resolve(strict=True)==root and not any(root.iterdir())
                       and stat.S_IMODE(root.stat().st_mode)==0o700,
                       "System fixture must be a fresh private home directory")
        system_identity=system_target(root,system_uuid)
    native.require(not (challenge and crash),"Select separate challenge and crash fixtures")
    native.require(not retained or ((challenge or crash) and probe is native.native_probe),
                   "Retained mode requires fixed native challenge or crash")
    fixture_name="nexus-r6-semantic-"+uuid4().hex if retained else "semantic-r5a"
    with source_volume(root,physical_uuid) as (uuid,mountpoint,volume), ExitStack() as stack:
        library=storage.open_dir(stack,volume,"Library",volume,fresh=False)
        private=storage.open_dir(stack,library,fixture_name,volume,fresh=True)
        originals=storage.open_dir(stack,private,"Originals",volume,fresh=True)
        queue=storage.open_dir(stack,private,"queue",volume,fresh=True)
        security=storage.open_dir(stack,private,"security",volume,fresh=True)
        path=root/"Library"/fixture_name
        native.require(storage.stamp(path.stat())==storage.stamp(os.fstat(private)),
                       "Fixture root changed")
        if retained:
            print("PHYSICAL SYNTHETIC ROOT:" if physical else "SYSTEM FIXTURE CORPUS:",path,flush=True)
        db_path=path/"queue"/"progress.sqlite"
        guardian_path=path/"security"/"guardian.sqlite"
        guardian=RuntimeGuardian(guardian_path,POLICY)
        scope=reader.Scope(uuid,mountpoint,f"Library/{fixture_name}/Originals".encode())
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
        challenge_evidence={}
        crash_evidence={}
        for purpose,label,count in ((classes.ReferencePurpose.FACT_CLAIMS,FACT,3),
                                   (classes.ReferencePurpose.FICTION,FICTION,2)):
            intent=dict(purpose=purpose,query=QUERY,limit=4,profile=profile)
            planned=plan.plan(sources,**intent)
            intent["expected_plan_sha256"]=planned.identity
            accepted=[]
            stage="positive"
            markers=[]
            attempts=[]
            changed_name=FILES[0][0]
            @contextmanager
            def admission(attempt,stop,deadline):
                if stop():
                    raise InterruptedError("Fixture revoked before admission")
                iso.wait_empty(group)
                iso.snapshot(group)
                attempts.append(attempt.identity)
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
                        if stage=="stop" and item.request.occurrence is not None:
                            def revoke():
                                # Another independent open description cannot
                                # take the coordinator's live directory lease.
                                storage.denied(lambda:storage.acquire(queue),WorkerBusy)
                                markers.append(item.request.identity)
                                guardian.set_stopped(True)
                            status,raw=probe(decoy,bundle,group,stop,prepared,case=case,on_sent=revoke)
                        else:
                            status,raw=probe(decoy,bundle,group,stop,prepared,case=case)
                        candidate=wire.accept(item,raw,expected_wire_sha256=prepared.wire_sha256,status=status)
                        if stop():
                            raise InterruptedError("Fixture revoked before candidate acceptance")
                        accepted.append((item.request.identity,case,candidate.envelope_sha256))
                        evidence.append(candidate.evidence)
                    if stage=="drift":
                        # Change only metadata of the generated fixture, not
                        # existing user content. Restoring mode cannot restore ctime.
                        file=path/"Originals"/changed_name
                        file.chmod(0o600)
                        file.chmod(0o400)
                        native.require(storage.stamp(file.stat())[:4]==original[changed_name][1][:4]
                            and file.stat().st_ctime_ns!=original[changed_name][1][-1],
                            "Synthetic drift control not established")
                    return worker.Response(attempt.identity,tuple(evidence))
                try:
                    yield run
                finally:
                    iso.wait_empty(group)
                    iso.snapshot(group)
            def execute(tokens):
                with closing(storage.connect(db_path)) as db:
                    native.require(db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Ledger integrity failure")
                    return worker.guarded_execute_fixture(guardian,db,queue,sources,**intent,
                        **tokens,admit_fixture=admission,cancelled=NO)

            if challenge and label is FACT:
                stage="stop"
                stale=grants(guardian,sources,intent)
                storage.denied(lambda:execute(stale),InterruptedError)
                native.require(len(markers)==1 and len(accepted)==1 and guardian.status()["stopped"]
                    and len(attempts)==1,"Sent source STOP did not prevent result")
                stopped_attempt=attempts[0]
                storage.acquire(queue)
                native.require(db_path.read_bytes()==before,"Revoked attempt changed ledger")
                guardian.set_stopped(False)
                stage="positive"
                accepted.clear()
                storage.denied(lambda:execute(stale),PermissionError)
                native.require(len(attempts)==1 and not accepted,"Replayed attempt admitted")
                challenge_evidence.update(stopped_attempt_sha256=stopped_attempt,
                    sent_request_sha256=markers[0],accepted_before_stop=1,
                    busy_lease_denied=True,replay_denied=True,stop_no_result=True)
                print("PASS: live source send STOP; contention denied; lease free; stale approvals denied",flush=True)

            if crash and label is FACT:
                from qualify_library_semantic_crash import crash_controller,hold
                stale=grants(guardian,sources,intent)
                crash_actions=(worker.SELECT_APPROVE,worker.INFER_APPROVE,worker.PUBLISH_APPROVE,reader.ELIGIBILITY)
                prior_audit={action:len(guardian.audit(action=action,decision="allow")) for action in crash_actions}
                requests=ranker.requests(sources,**intent)
                selected=requests[1]
                native.require(selected.occurrence is not None,"Missing source crash request")
                def controller(marker):
                    # No inherited SQLite connection or grant transfer. Each
                    # Guardian owns process-local approvals; only audit persists.
                    child_guardian=RuntimeGuardian(guardian_path,POLICY)
                    @contextmanager
                    def admission_crash(attempt,stop,deadline):
                        def run(actual,inputs,stop,deadline):
                            native.require(actual==attempt and not stop()
                                and tuple(x.request for x in inputs)==requests,
                                "Crash attempt request coverage changed")
                            item=inputs[1]
                            case=next((key for key in native.SOURCE_CASES
                                       if native.CASES[key]==item.content),None)
                            native.require(case is not None and item.request==selected,
                                           "Unexpected exact crash source")
                            prepared=wire.prepare(item)
                            native.require(prepared.body==native.fixed_body(case),
                                           "Crash source wire changed")
                            # No query or source vector has been accepted.
                            # Hold the exact source request after transmission.
                            probe(decoy,bundle,group,stop,prepared,case=case,
                                on_sent_pid=lambda pid:hold(marker,pid,attempt.identity,item.request.identity))
                            raise RuntimeError("Crash challenge returned unexpectedly")
                        yield run
                    with closing(storage.connect(db_path)) as db:
                        worker.guarded_execute_fixture(child_guardian,db,queue,sources,**intent,
                            **grants(child_guardian,sources,intent),admit_fixture=admission_crash,cancelled=NO)
                    raise RuntimeError("Crash attempt published unexpectedly")
                crash_evidence=crash_controller(controller,group,selected.identity)
                native.require(db_path.read_bytes()==before,"Crashed controller changed source ledger")
                storage.acquire(queue)
                guardian=RuntimeGuardian(guardian_path,POLICY)
                native.require(not guardian.status()["stopped"],"Unexpected persistent Guardian stop")
                native.require(all(len(guardian.audit(action=a,decision="allow"))==prior_audit[a]
                    +(len(sources) if a==reader.ELIGIBILITY else 1) for a in crash_actions),
                    "Crashed controller independent approval audit missing")
                storage.denied(lambda:execute(stale),PermissionError)
                native.require(not attempts and not accepted,"Crash replay reached admission")
                crash_evidence.update(ledger_unchanged=True,lease_released=True,
                     prior_instance_grants_denied=True,child_approval_audit=True,accepted_before_crash=0)
                print("PASS: controller SIGKILL; native pidfd exited; ledger intact; prior-instance grants denied",flush=True)

            out=execute(grants(guardian,sources,intent))
            if crash and label is FACT:
                native.require(out.attempt_sha256!=crash_evidence["crashed_attempt_sha256"],
                               "Retry reused crashed attempt")
                crash_evidence["fresh_attempt_sha256"]=out.attempt_sha256
                print("PASS: reopened metadata, fresh grants and full ranking after crash",flush=True)
            if challenge and label is FACT:
                native.require(out.attempt_sha256!=stopped_attempt,"Retry reused revoked attempt")
                challenge_evidence["fresh_attempt_sha256"]=out.attempt_sha256
                print("PASS: reopened ledger and fresh approvals produced complete ranking",flush=True)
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
            if challenge and label is FICTION:
                stage="drift"
                accepted.clear()
                before_attempts=len(attempts)
                storage.denied(lambda:execute(grants(guardian,sources,intent)),PermissionError)
                native.require(len(attempts)==before_attempts+1 and len(accepted)==count+1,
                               "Drift challenge did not reach final publication check")
                altered=path/"Originals"/changed_name
                data,stamp=original[changed_name]
                current=storage.stamp(altered.stat())
                native.require(current[:4]==stamp[:4] and current[-1]!=stamp[-1]
                    and altered.read_bytes()==data,"Unexpected fixture drift")
                original[changed_name]=(data,current)
                challenge_evidence.update(drift_attempt_sha256=attempts[-1],drift_no_result=True,
                                          drift_bytes_preserved=True,drift_original_stamp=stamp,drift_final_stamp=current)
                print("PASS: exact native responses rejected after synthetic source metadata drift",flush=True)
        native.require(db_path.read_bytes()==before,"Semantic fixture modified durable source checkpoints")
        with worker_lease(queue):
            pass
        for name,(data,stamp) in original.items():
            file=path/"Originals"/name
            native.require(storage.stamp(file.stat())==stamp and file.read_bytes()==data,
                           "Synthetic original changed")
        actions=(*worker.ACTIONS,*worker.APPROVALS,ledger.CREATE,ledger.CHECKPOINT)
        if challenge:
            actions+=("guardian.stop","guardian.resume")
        for action in actions:
            native.require(guardian.audit(action=action,decision="allow"),"Missing fixture audit")
        with closing(sqlite3.connect(guardian_path.as_uri()+"?mode=ro",uri=True)) as audit:
            native.require(audit.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Guardian integrity failure")
        for db_file in (db_path,guardian_path):
            native.require(not any(Path(str(db_file)+suffix).exists() for suffix in ("-wal","-shm","-journal")),
                           "Residual fixture transaction file")
            native.require(all(text.encode() not in db_file.read_bytes() for text in native.CASES.values()),
                           "Raw fixture content persisted in metadata")
        print("PASS: exact original bytes; only intentional synthetic drift metadata changed; checkpoints unchanged"
              if challenge else "PASS: native class-separated provenance, unchanged durable checkpoints and originals",flush=True)
        evidence=dict(rankings=result,production_qualified=False,review_required=True,
                    physical_ext4=physical,synthetic=True,**({"challenge":challenge_evidence} if challenge else {}),
                    **({"crash":crash_evidence} if crash else {}))
        if retained:
            # System ext4 is a distinct synthetic storage mode. Physical
            # volume qualification continues to require the real pin above.
            def verify_retained_root():
                if physical:
                    native.require(storage.physical_target(root,physical_uuid)==(uuid,mountpoint)
                                   and storage.mount_id_matches(volume,root),
                                   "Physical mount changed")
                else:
                    native.require(system_target(root,system_uuid)==system_identity
                                   and (os.fstat(volume).st_dev,os.fstat(volume).st_ino)==system_identity,
                                   "System fixture root changed")
                native.require(storage.stamp(path.stat())==storage.stamp(os.fstat(private)),
                               "Retained fixture path changed")
            verify_retained_root()
            ledger_digest=durable_digest(queue,"progress.sqlite")
            audit_digest=durable_digest(security,"guardian.sqlite")
            native.require(ledger_digest==sha256(before).hexdigest(),"Durable ledger changed")
            for filename,(data,_) in original.items():
                native.require(durable_digest(originals,filename)==sha256(data).hexdigest(),
                               "Retained original digest changed")
            for directory in (originals,queue,security,private,library):
                os.fsync(directory)
            evidence.update(schema="library-semantic-r6-v1",volume_uuid=uuid,
                fixture_name=fixture_name,mode="crash" if crash else "challenge",
                model=native.MODEL,manifest_sha256=profile.digest,
                engine_sha256=bundle.engine.sha256,dimensions=native.DIMENSIONS,
                ledger_sha256=ledger_digest,guardian_sha256=audit_digest,
                sources=[dict(filename=filename,source_sha256=sha256(data).hexdigest(),
                              stamp=stamp) for filename,(data,stamp) in original.items()],
                service_completion_required=True)
            if system:
                evidence.update(schema="library-semantic-r6-system-fixture-v1",
                    system_ext4_fixture=True,system_filesystem_uuid=system_uuid,
                    volume_discovery_substituted=True)
            raw=json.dumps(evidence,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            storage.write_new(private,"evidence.json",raw)
            native.require(durable_digest(private,"evidence.json")==sha256(raw).hexdigest(),
                           "Retained evidence digest changed")
            verify_retained_root()
            prefix="PHYSICAL" if physical else "SYSTEM FIXTURE"
            print(prefix+" EVIDENCE:",path/"evidence.json",flush=True)
            print(prefix+" EVIDENCE SHA-256:",sha256(raw).hexdigest(),flush=True)
        return evidence
