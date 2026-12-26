#!/usr/bin/env python3
"""R6: exact synthetic knowledge flow on explicitly selected physical ext4.

No corpus scan, actual user documents, production DB, model, or network.
Only unique private fixture leaves are created. Physical evidence is retained.
"""
import argparse
from contextlib import contextmanager, ExitStack, closing
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import re
import signal
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/backend"))
from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_inventory import InventoryEntry
from nexus.library_media_store import _mount
from nexus.library_volume_handle import pin_volume, mount_id_matches
from nexus.library_volumes import inspect_capacity, inspect_volume
from nexus.library_knowledge_preview import SourceClaim
from nexus import library_knowledge_reader as reader
from nexus import library_knowledge_classification as classes
from nexus import library_knowledge_progress as ledger
from nexus import library_knowledge_reference as ref
from nexus import library_knowledge_search as search
from nexus import library_knowledge_search_batch as batch
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
POLICY = Policy(frozenset({
    reader.READ, reader.PREVIEW, classes.CLASSIFY, ledger.CREATE, ledger.CHECKPOINT,
    ledger.INSPECT, ref.REFERENCE, search.SEARCH, batch.SEARCH, "guardian.stop", "guardian.resume"
}), frozenset({reader.ELIGIBILITY, classes.REVIEW, ref.APPROVE, search.APPROVE, batch.APPROVE}))
NO = lambda: False
QUERY = "café trem"
PURPOSE = classes.ReferencePurpose.FACT_CLAIMS
LIMIT = 4


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def denied(call, error=PermissionError):
    try:
        call()
    except error:
        return
    raise RuntimeError("Unexpected fixture authorization")


def physical_target(data_dir, expected_uuid):
    path = Path(data_dir)
    require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
                         expected_uuid or "") is not None, "Explicit ext4 UUID required")
    require(path.is_absolute() and path != Path("/") and path.resolve(strict=True) == path,
            "Exact non-root physical mount required")
    result = subprocess.check_output(["/usr/bin/findmnt", "--json", "--mountpoint", str(path),
        "--output", "TARGET,UUID,FSTYPE,OPTIONS"], text=True, timeout=5)
    mounts = json.loads(result)["filesystems"]
    require(len(mounts) == 1, "Expected one physical mount")
    mount = mounts[0]
    require(mount["target"] == str(path) and mount["uuid"] == expected_uuid
            and mount["fstype"] == "ext4" and "rw" in mount["options"].split(","),
            "Physical UUID, ext4 or read/write mount mismatch")
    require(inspect_volume(expected_uuid, str(path))["status"] == "available",
            "Physical volume identity unavailable")
    require(inspect_capacity(expected_uuid, str(path), reserve_bytes=64*1024*1024,
                             requested_bytes=4*1024*1024)["status"] == "available",
            "Physical volume not writable or insufficient reserve")
    return expected_uuid, str(path)


@contextmanager
def fixture_volume(path):
    # Explicit synthetic substitution for development only, never fallback.
    uuid, mountpoint = "fixture-volume", str(path)
    @contextmanager
    def pin(value, target):
        require((value, target) == (uuid, mountpoint), "Fixture volume mismatch")
        fd = os.open(path, DIR)
        try:
            yield fd
        finally:
            os.close(fd)
    with patch.object(reader, "pin_volume", pin), \
            patch.object(reader, "mount_id_matches", lambda fd, p: p == path), \
            patch.object(reader, "inspect_volume", lambda u, p: {"status": "available"}):
        with pin(uuid, mountpoint) as fd:
            yield uuid, mountpoint, fd


def open_dir(stack, parent, name, volume, *, fresh):
    if fresh:
        os.mkdir(name, mode=0o700, dir_fd=parent)  # no reuse
        os.fsync(parent)
    fd = os.open(name, DIR, dir_fd=parent)
    stack.callback(os.close, fd)
    _mount(fd, volume)
    info = os.fstat(fd)
    require(info.st_uid == os.getuid() and not info.st_mode & (0o077 if fresh else 0o022),
            "Unsafe parent or fixture directory")
    return fd


def write_new(fd, name, data, mode=0o400):
    file = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                   0o600, dir_fd=fd)
    try:
        with os.fdopen(file, "wb", closefd=False) as out:
            out.write(data)
            out.flush()
        os.fchmod(file, mode)
        os.fsync(file)
        info = os.fstat(file)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == len(data),
                "Fixture write mismatch")
    finally:
        os.close(file)
    os.fsync(fd)
    return info


def stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def connect(path):
    # Only controller-owned newly created DBs; existing evidence is reopened
    # exclusively by this fixture. umask is set before creating them.
    db = sqlite3.connect(path, timeout=.15)
    db.execute("PRAGMA synchronous=FULL")
    return db


def tokens(g, source):
    return g.approve(reader.ELIGIBILITY, source.scope.approval_scope(source.claim))


def checkpoint(g, db, fd, source, revision, cancelled=NO):
    return ledger.guarded_checkpoint(g, db, fd, source.scope, source.claim, source.candidate,
        source.decisions, expected_job_sha256=source.expected_job_sha256,
        expected_revision=revision, source_approval=tokens(g,source), cancelled=cancelled)


def inspect(g, db, fd, source):
    return ledger.guarded_inspect(g, db, fd, source.scope, source.claim, source.candidate,
        source.decisions, expected_job_sha256=source.expected_job_sha256, cancelled=NO)


def abrupt_checkpoint(db_path, guardian_path, directory_fd, source):
    """Dedicated child is killed with uncommitted ninth occurrence."""
    ctx = multiprocessing.get_context("fork")
    recv, send = ctx.Pipe(duplex=False)

    def child():
        recv.close()
        guardian = RuntimeGuardian(guardian_path, POLICY)
        with closing(connect(db_path)) as db:
            def cut():
                count = db.execute("SELECT count(*) FROM knowledge_library_checkpoints WHERE identity=?",
                                   (source.expected_job_sha256,)).fetchone()[0]
                if count == 9:
                    send.send("uncommitted-ninth")
                    sleep(40)
                    raise RuntimeError("Fixture supervisor did not stop child")
                return False
            checkpoint(guardian, db, directory_fd, source, 8, cut)

    worker = ctx.Process(target=child)
    worker.start()
    send.close()
    try:
        require(recv.poll(30) and recv.recv() == "uncommitted-ninth",
                "Child did not reach exact crash point")
        denied(lambda: acquire(directory_fd), WorkerBusy)
        worker.kill()
        worker.join(5)
        require(worker.exitcode == -signal.SIGKILL, "Child SIGKILL not confirmed")
    finally:
        if worker.is_alive():
            worker.kill()
            worker.join(5)
        worker.close()
        recv.close()


def acquire(fd):
    with worker_lease(fd):
        pass


def qualifies(volume_fd, uuid, mountpoint, *, physical=False):
    name = "nexus-r6-knowledge-" + uuid4().hex
    root = Path(mountpoint) / "Library" / name
    with ExitStack() as stack:
        library = open_dir(stack, volume_fd, "Library", volume_fd, fresh=False)
        private = open_dir(stack, library, name, volume_fd, fresh=True)
        print("SYNTHETIC ROOT:", root, flush=True)
        originals = open_dir(stack, private, "Originals", volume_fd, fresh=True)
        queue = open_dir(stack, private, "queue", volume_fd, fresh=True)
        security = open_dir(stack, private, "security", volume_fd, fresh=True)
        require(stamp(root.stat()) == stamp(os.fstat(private)), "Fixture root identity changed")
        db_path, guardian_path = root/"queue"/"progress.sqlite", root/"security"/"guardian.sqlite"
        with closing(connect(db_path)) as db:
            ledger.initialize(db, queue)
        guardian = RuntimeGuardian(guardian_path, POLICY)
        scope = reader.Scope(uuid, mountpoint, f"Library/{name}/Originals".encode())
        sources, original_stamps, payloads = [], {}, {}
        labels = (classes.EvidenceClass.FACT_CLAIM, classes.EvidenceClass.FACT_CLAIM,
                  classes.EvidenceClass.FICTION, classes.EvidenceClass.HYPOTHESIS,
                  classes.EvidenceClass.OPINION, classes.EvidenceClass.UNKNOWN)
        with closing(connect(db_path)) as db:
            for filename in ("first.jsonl", "second.jsonl"):
                lines = ["café trem", "café", "café trem trem trem", "hipótese", "opinião",
                         "desconhecido", "outro", "outro", "outro", "outro"]
                data = "".join(json.dumps({"text": text}, ensure_ascii=False)+"\n" for text in lines).encode()
                info = write_new(originals, filename, data)
                original_stamps[filename], payloads[filename] = stamp(info), data
                entry = InventoryEntry(scope.source_root+b"/"+filename.encode(),info.st_size,
                                       info.st_mtime_ns,info.st_ino,info.st_ctime_ns)
                claim = SourceClaim(uuid,scope.source_root,entry,"jsonl",sha256(data).hexdigest(),
                                    sha256(b"NEXUS synthetic eligibility fixture only").hexdigest())
                candidate = reader.guarded_preview(guardian,scope,claim,
                    approval=guardian.approve(reader.ELIGIBILITY,scope.approval_scope(claim)),cancelled=NO)
                decisions = tuple(classes.ClassDecision(i,d,labels[i-1] if i<=len(labels)
                    else classes.EvidenceClass.UNKNOWN) for i,d in enumerate(candidate.record_sha256,1))
                job = ledger.plan(scope,claim,candidate,decisions)
                source = batch.Source(scope,claim,candidate,decisions,job.identity)
                ledger.guarded_create(guardian,db,queue,scope,claim,candidate,decisions,
                    expected_job_sha256=job.identity,source_approval=tokens(guardian,source),
                    classification_approval=guardian.approve(classes.REVIEW,
                        classes.approval_scope(candidate,decisions)),cancelled=NO)
                sources.append(source)
                checkpoint(guardian,db,queue,source,0)
            first = inspect(guardian,db,queue,sources[0])
            second = checkpoint(guardian,db,queue,sources[1],8)
            require(first.completed == 8 and second.completed == 10, "Incorrect initial checkpoints")
        os.fsync(queue)
        os.fsync(security)
        print("PASS: two exact synthetic sources, independent classifications, durable checkpoints",flush=True)

        abrupt_checkpoint(db_path,guardian_path,queue,sources[0])
        guardian = RuntimeGuardian(guardian_path,POLICY)
        with closing(connect(db_path)) as db:
            require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite recovery failed")
            acquire(queue)
            require(inspect(guardian,db,queue,sources[0]) == first
                    and inspect(guardian,db,queue,sources[1]) == second, "Crash changed committed chain")
            complete = checkpoint(guardian,db,queue,sources[0],8)
            require(complete.completed==10 and complete.checkpoint_sha256[:8]==first.checkpoint_sha256,
                    "Checkpoint resume changed prefix")
            print("PASS: child SIGKILL, uncommitted batch rolled back, lease free, exact resume",flush=True)

            sources=tuple(sources)
            def multi(purpose=PURPOSE, *, cancelled=NO):
                grants=tuple(batch.Grant(s.expected_job_sha256,
                    guardian.approve(search.APPROVE,search.approval_scope(s.scope,s.claim,s.candidate,
                        s.decisions,purpose=purpose,query=QUERY,limit=LIMIT)),
                    tokens(guardian,s)) for s in sources)
                approval=guardian.approve(batch.APPROVE,batch.approval_scope(sources,
                    purpose=purpose,query=QUERY,limit=LIMIT))
                return batch.guarded_search(guardian,db,queue,sources,purpose=purpose,
                    query=QUERY,limit=LIMIT,approval=approval,grants=grants,cancelled=cancelled)
            denied(lambda: multi(classes.ReferencePurpose.VERIFIED_FACTS))
            denied(lambda: multi(cancelled=lambda:True),InterruptedError)
            guardian.set_stopped(True)
            denied(multi)
            guardian.set_stopped(False)
            result=multi()
            require(result.total_matches==4 and len(result.hits)==4 and len(result.sources)==2
                    and not result.factual_verification and result.review_required,
                    "Incorrect class-separated batch result")
            require(result.hits[0].hit.record_sha256==result.hits[1].hit.record_sha256
                    and result.hits[0].hit.checkpoint_sha256!=result.hits[1].hit.checkpoint_sha256,
                    "Duplicate source provenance lost")
            fiction=multi(classes.ReferencePurpose.FICTION)
            require(len(fiction.hits)==2 and all(h.hit.ordinal==3 for h in fiction.hits),
                    "Fiction routing mismatch")
            hit=result.hits[0]
            source=next(s for s in sources if s.expected_job_sha256==hit.job_sha256)
            args=(guardian,db,queue,source.scope,source.claim,source.candidate,source.decisions)
            kw=dict(expected_job_sha256=hit.job_sha256,purpose=PURPOSE,ordinal=hit.hit.ordinal,
                    cancelled=NO)
            denied(lambda: ref.guarded_reference(*args,**kw,approval="invalid",source_approval="invalid"))
            opened=ref.guarded_reference(*args,**kw,approval=guardian.approve(ref.APPROVE,
                ref.approval_scope(source.scope,source.claim,source.candidate,source.decisions,
                                   purpose=PURPOSE,ordinal=hit.hit.ordinal)),source_approval=tokens(guardian,source))
            require(opened.record_sha256==hit.hit.record_sha256 and opened.checkpoint_sha256==hit.hit.checkpoint_sha256
                    and opened.content=='{"text":"café trem"}' and not opened.factual_verification,
                    "Reference binding mismatch")
            require(db.execute("SELECT count(*) FROM knowledge_library_jobs").fetchone()==(2,)
                    and db.execute("SELECT count(*) FROM knowledge_library_checkpoints").fetchone()==(20,)
                    and db.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Ledger integrity failed")
            print("PASS: STOP/cancel denied, multi-source ranking, separate fiction and exact reference",flush=True)

        for filename,data in payloads.items():
            fd=os.open(filename,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=originals)
            try:
                require(stamp(os.fstat(fd))==original_stamps[filename] and os.pread(fd,len(data)+1,0)==data,
                        "Original fixture changed")
            finally:
                os.close(fd)
        for action in (reader.ELIGIBILITY,classes.REVIEW,ledger.CHECKPOINT,search.APPROVE,batch.APPROVE,ref.APPROVE,"guardian.stop","guardian.resume"):
            require(guardian.audit(action=action,decision="allow"),"Expected Guardian audit absent")
        with closing(sqlite3.connect(guardian_path.as_uri()+"?mode=ro",uri=True)) as audit:
            require(audit.execute("PRAGMA quick_check").fetchall()==[("ok",)],"Guardian DB integrity failed")
        acquire(queue)
        for path in (db_path,guardian_path):
            require(not any(Path(str(path)+suffix).exists() for suffix in ("-wal","-shm","-journal")),
                    "Unexpected residual database journal")
        ledger_bytes, audit_bytes = db_path.read_bytes(), guardian_path.read_bytes()
        require(QUERY.encode() not in ledger_bytes and QUERY.encode() not in audit_bytes,
                "Raw query or content persisted")
        if physical:
            require(mount_id_matches(volume_fd,Path(mountpoint))
                    and inspect_volume(uuid,mountpoint)["status"]=="available",
                    "Physical mount changed before evidence publication")
        os.fsync(queue)
        os.fsync(security)
        evidence={"schema":"library-knowledge-r6-v1","synthetic":True,"production_qualified":False,
                  "physical_ext4":physical,"volume_uuid":uuid,
                  "ledger_sha256":sha256(ledger_bytes).hexdigest(),
                  "guardian_sha256":sha256(audit_bytes).hexdigest(),
                  "sources":[{"filename":name,"source_sha256":sha256(data).hexdigest(),
                              "stamp":original_stamps[name]} for name,data in payloads.items()],
                  "jobs":[{"job_sha256":s.expected_job_sha256,"preview_sha256":s.candidate.identity,
                            "classification_sha256":ledger.plan(s.scope,s.claim,s.candidate,s.decisions).plan.identity,
                            "checkpoint_sha256":state.checkpoint_sha256}
                          for s,state in zip(sources,(complete,second))],
                  "selection_sha256":result.selection_sha256,
                  "hits":[{"job_sha256":h.job_sha256,"ordinal":h.hit.ordinal,
                           "record_sha256":h.hit.record_sha256,"checkpoint_sha256":h.hit.checkpoint_sha256}
                          for h in result.hits],"review_required":True}
        write_new(private,"evidence.json",json.dumps(evidence,sort_keys=True,separators=(",",":")).encode())
        print("PASS: exact original bytes/inodes/timestamps, SQLite integrity, Guardian audit, leases released",flush=True)
        print("EVIDENCE:",root/"evidence.json",flush=True)
        return root


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--data-dir")
    mode.add_argument("--fixture-filesystem",action="store_true")
    parser.add_argument("--expected-uuid")
    args=parser.parse_args()
    require(os.geteuid()!=0,"Run as normal Launcher user, not root")
    os.umask(0o077)
    if args.fixture_filesystem:
        require(args.expected_uuid is None,"Fixture mode does not accept physical UUID")
        with TemporaryDirectory(prefix="nexus-knowledge-r6-") as tmp:
            path=Path(tmp)
            (path/"Library").mkdir(mode=0o700)
            with fixture_volume(path) as (uuid,mountpoint,fd):
                qualifies(fd,uuid,mountpoint)
        print("=== V1.2.7 R6 KNOWLEDGE FIXTURE PASS (NOT PHYSICAL) ===")
    else:
        uuid,mountpoint=physical_target(args.data_dir,args.expected_uuid)
        with pin_volume(uuid,mountpoint) as fd:
            require(mount_id_matches(fd,Path(mountpoint)),"Mount identity changed")
            qualifies(fd,uuid,mountpoint,physical=True)
        print("=== V1.2.7 R6 KNOWLEDGE PHYSICAL EXT4 PASS ===")


if __name__=="__main__":
    main()
