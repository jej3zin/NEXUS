#!/usr/bin/env python3
"""R6c native checkpoint-resume-to-quarantine acceptance; synthetic isolated source only.

Select an actual non-root ext4 data directory, or explicitly use the test-only
filesystem fixture mode. Never connect to external peers or production data.
"""
import argparse
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from qualify_library_torrent_isolation import Decoys, exercise_worker, META, DIGEST, DATA
from qualify_library_torrent_relay import check_namespace
from qualify_library_torrent_resume import ResumeSource, FIRST, MISSING, PIECE_SIZE
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_native_job as native
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_storage as storage
from nexus import library_acquisition_torrent as torrent
from nexus.library_acquisition_state import State, Event
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects
from nexus.library_quarantine_worker import worker_lease
from nexus.library_volumes import inspect_volume

PEER=b"-NX0003-"+b"2"*12
FIXTURE=torrent.Fixture(META,DIGEST,PEER,len(DATA),30)
REQUEST="b"*32


def physical_volume(parent):
    path=Path(parent)
    if not path.is_absolute() or path.resolve(strict=True)!=path or not path.is_dir():
        raise SystemExit("Choose a real absolute data directory")
    records=json.loads(subprocess.check_output(["findmnt","--json","--target",str(path),
        "--output","TARGET,UUID,FSTYPE"],text=True,timeout=5))["filesystems"]
    if len(records)!=1 or records[0]["fstype"]!="ext4":
        raise SystemExit("A single ext4 data mount is required")
    uuid,mountpoint=records[0]["uuid"],records[0]["target"]
    if inspect_volume(uuid,mountpoint)["status"]!="available":
        raise SystemExit("Root filesystem or unqualified volume refused")
    return path,uuid,mountpoint


@contextmanager
def fixture_volume(root):
    """Explicit qualification-only substitution; never a production fallback."""
    uuid="synthetic-volume"
    mountpoint=str(root)
    @contextmanager
    def pin(value,path):
        if (value,path)!=(uuid,mountpoint):
            raise PermissionError("Fixture volume mismatch")
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            yield fd
        finally:
            os.close(fd)
    with patch.object(storage,"pin_volume",pin), \
         patch.object(storage,"mount_id_matches",lambda fd,path:path==root), \
         patch.object(storage,"inspect_volume",lambda u,p:{"status":"available"}):
        yield uuid,mountpoint


def qualify(root,uuid,mountpoint):
    jobs,partial_dir,qroot,objects=[root/name for name in ("jobs","partial","qdb","quarantine")]
    for folder in (jobs,partial_dir,qroot,objects):
        folder.mkdir(mode=0o700)
    with ExitStack() as stack:
        db=sqlite3.connect(jobs/"jobs.sqlite",timeout=.15)
        qdb=sqlite3.connect(qroot/"quarantine.sqlite",timeout=.15)
        stack.callback(db.close)
        stack.callback(qdb.close)
        df=os.open(jobs,os.O_RDONLY|os.O_DIRECTORY)
        qf=os.open(objects,os.O_RDONLY|os.O_DIRECTORY)
        stack.callback(os.close,df)
        stack.callback(os.close,qf)
        queue.initialize(db)
        initialize(qdb)
        initialize_objects(qdb)
        handoff.initialize_links(qdb)
        guardian=RuntimeGuardian(root/"guardian.sqlite",Policy(allowed=frozenset({
            gates.ENQUEUE,gates.RECOVER,gates.CONTROL,*native.ACTIONS,
            "guardian.stop","guardian.resume"})))
        gates.guarded_enqueue(guardian,db,REQUEST,queue.Protocol.BITTORRENT,
            FIXTURE.source_digest,FIXTURE.policy_digest,FIXTURE.max_bytes,cancelled=lambda:False)
        opts=dict(fixture=FIXTURE,uuid=uuid,mountpoint=mountpoint,
                  relative_dir=str(partial_dir.relative_to(mountpoint)),
                  reserve_bytes=0,cancelled=lambda:False,timeout_seconds=90)

        def run(revision,worker):
            return native.guarded_native_job(guardian,db,df,qdb,qf,REQUEST,revision,
                                             run_worker=worker,**opts)

        def native_worker(root_name, relay, stop, prefix, progress, source):
            folder=root/root_name
            folder.mkdir(mode=0o700)
            def serve(sock,info,requested):
                source.serve(sock,info,monotonic()+30)
                requested.update(source.ledger.ranges)
            with Decoys(folder) as decoys:
                report,data=exercise_worker(folder,decoys,bound_relay=relay,cancelled=stop,
                    return_data=True,source_runner=serve,prefix=prefix,progress=progress)
                assert report["rechecked_pieces"]==len(prefix)//PIECE_SIZE
                return data

        # First engine serves only the first two complete pieces. Revocation
        # happens on the DB owner thread after the independent relay has
        # committed those pieces and native has an outstanding missing request.
        source=ResumeSource(interrupt=True)
        expected=len(FIRST)*PIECE_SIZE
        def interrupted(relay,stop,prefix,checkpoint):
            assert prefix==b""
            def progress():
                saved=checkpoint()
                if saved==expected and source.stalled.is_set():
                    guardian.set_stopped(True)
            return native_worker("worker-interrupted",relay,stop,prefix,progress,source)

        try:
            run(0,interrupted)
        except (InterruptedError,PermissionError):
            assert source.stalled.is_set() and guardian.status()["stopped"]
        else:
            raise AssertionError("Interrupted native job unexpectedly published")
        assert source.ledger.verify()==expected
        assert queue._get(db,REQUEST).state is State.TRANSFERRING
        cp=storage._read_checkpoint(db,REQUEST)
        assert cp.size==expected and cp.sha256==hashlib.sha256(DATA[:expected]).hexdigest()
        assert (partial_dir/(REQUEST+".partial")).read_bytes()==DATA[:expected]
        assert qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()[0]==0
        with worker_lease(df):
            pass
        db.close()
        qdb.close()
        db=sqlite3.connect(jobs/"jobs.sqlite",timeout=.15)
        qdb=sqlite3.connect(qroot/"quarantine.sqlite",timeout=.15)
        stack.callback(db.close)
        stack.callback(qdb.close)
        assert storage._read_checkpoint(db,REQUEST)==cp
        assert queue._get(db,REQUEST).state is State.TRANSFERRING
        assert qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()[0]==0
        print(f"PASS: durable checkpoint {expected} verified bytes after DB reopen; Guardian revoked; no quarantine receipt",flush=True)

        # Exact durable bytes are supplied to a fresh isolated worker. It must
        # recheck the seed on disk; neither the relay nor the synthetic peer
        # permits retransmission of retained pieces.
        guardian.set_stopped(False)
        gates.guarded_recover(guardian,db,df,REQUEST,1,cancelled=lambda:False)
        gates.guarded_control(guardian,db,REQUEST,2,Event.REQUEUE,cancelled=lambda:False)
        resumed=ResumeSource(interrupt=False)
        def restart(relay,stop,prefix,checkpoint):
            assert prefix==DATA[:expected]
            return native_worker("worker-restarted",relay,stop,prefix,checkpoint,resumed)
        receipt=run(3,restart)
        missing=resumed.ledger.verify()
        assert missing==len(MISSING)*PIECE_SIZE and missing==len(DATA)-expected
        print(f"PASS: fresh native disk recheck; only {missing} missing bytes transferred",flush=True)
        assert receipt.sha256==DIGEST and receipt.size==len(DATA) and receipt.revision==6
        assert queue._get(db,REQUEST).state is State.QUARANTINED
        row=qdb.execute("""SELECT i.state,o.object_name FROM quarantine_items i
            JOIN quarantine_objects o ON o.item_id=i.id WHERE i.id=?""",(receipt.item_id,)).fetchone()
        assert row[0]=="pending"
        assert (partial_dir/(REQUEST+".partial")).read_bytes()==DATA
        assert (objects/row[1]).read_bytes()==DATA
        assert qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()[0]==1
        for action in native.ACTIONS:
            assert guardian.audit(action=action,decision="allow")
        with worker_lease(df),worker_lease(qf):
            pass
        print("PASS: fresh revision, authenticated native relay, durable partial and pending quarantine",flush=True)
        print("SHA-256:",receipt.sha256)
        print("PASS: exact retained original, one quarantine item, Guardian audit, leases released",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--data-dir",help="Existing writable absolute directory on separate ext4 volume")
    group.add_argument("--fixture-filesystem",action="store_true",
                       help="Explicitly substitute volume discovery; physical disk remains unqualified")
    args=parser.parse_args()
    check_namespace()
    if args.fixture_filesystem:
        with TemporaryDirectory(prefix="nexus-native-job-fixture-") as tmp:
            root=Path(tmp)
            with fixture_volume(root) as (uuid,mountpoint):
                qualify(root,uuid,mountpoint)
        print("NOTE: volume discovery substituted; physical ext4 not qualified")
        print("=== R6c NATIVE RESUME FIXTURE PASS ===")
    else:
        parent,uuid,mountpoint=physical_volume(args.data_dir)
        with TemporaryDirectory(prefix="nexus-native-job-",dir=parent) as tmp:
            qualify(Path(tmp),uuid,mountpoint)
        print("=== R6c NATIVE RESUME PHYSICAL EXT4 PASS ===")


if __name__=="__main__":
    main()
