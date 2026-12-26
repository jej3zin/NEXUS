"""Operator-selected ext4 data-volume qualification; synthetic bytes only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"apps/backend"))
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_http as http
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_storage as storage
from nexus.library_acquisition_state import Event, State
from nexus.library_quarantine_guardian import STAGE
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects
from nexus.library_volumes import inspect_volume


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent",help="Existing writable directory on a non-root ext4 data volume")
    args=parser.parse_args()
    parent=Path(args.parent)
    if not parent.is_absolute() or parent.resolve(strict=True)!=parent or not parent.is_dir():
        raise SystemExit("Choose a real absolute directory, not a symlink")
    raw=subprocess.check_output(["findmnt","--json","--target",str(parent),
        "--output","TARGET,UUID,FSTYPE"],text=True,timeout=5)
    records=json.loads(raw)["filesystems"]
    if len(records)!=1 or records[0]["fstype"]!="ext4":
        raise SystemExit("A single ext4 data mount is required")
    uuid=records[0]["uuid"]
    mountpoint=records[0]["target"]
    if inspect_volume(uuid,mountpoint)["status"]!="available":
        raise SystemExit("Volume not qualified; root and unmatched devices are refused")
    data=b"NEXUS synthetic physical handoff fixture\n"*1024
    digest=hashlib.sha256(data).hexdigest()
    source=http.Source(queue.Protocol.HTTP,8080,"/fixture",len(data),digest,'"r6a"')
    policy=http.Policy(source.digest,len(data),5)
    request="a"*32
    stop=lambda:False

    with TemporaryDirectory(prefix="nexus-r6a-",dir=parent) as tmp:
        root=Path(tmp)
        folders=[root/name for name in ("queue","partial","qdb","quarantine")]
        for folder in folders:
            folder.mkdir(mode=0o700)
        jobs,partial,qroot,objects=folders
        db=sqlite3.connect(jobs/"queue.sqlite",timeout=.15)
        qdb=sqlite3.connect(qroot/"quarantine.sqlite",timeout=.15)
        df=os.open(jobs,os.O_RDONLY|os.O_DIRECTORY)
        qf=os.open(objects,os.O_RDONLY|os.O_DIRECTORY)
        try:
            queue.initialize(db)
            initialize(qdb)
            initialize_objects(qdb)
            handoff.initialize_links(qdb)
            guardian=RuntimeGuardian(root/"guardian.sqlite",Policy(allowed=frozenset({
                gates.ENQUEUE,storage.STORAGE,handoff.HANDOFF,STAGE})))
            gates.guarded_enqueue(guardian,db,request,source.protocol,source.digest,policy.digest,
                policy.max_bytes,cancelled=stop)
            db.execute("BEGIN IMMEDIATE")
            queue.apply_event(db,request,0,Event.START)
            db.commit()
            options=dict(uuid=uuid,mountpoint=mountpoint,
                relative_dir=str(partial.relative_to(mountpoint)),reserve_bytes=0,cancelled=stop)
            cp=storage.guarded_append(guardian,db,df,request,1,expected_offset=0,data=data,**options)
            assert cp.sha256==digest
            print("PASS: real pinned ext4 checkpoint",flush=True)
            receipt=handoff.guarded_handoff(guardian,db,df,qdb,qf,request,1,
                source=source,policy=policy,**options)
            assert receipt.sha256==digest and receipt.size==len(data) and receipt.revision==3
            assert queue._get(db,request).state is State.QUARANTINED
            row=qdb.execute("""SELECT i.state,o.object_name FROM quarantine_items i
                JOIN quarantine_objects o ON o.item_id=i.id WHERE i.id=?""",(receipt.item_id,)).fetchone()
            assert row[0]=="pending"
            assert (partial/(request+".partial")).read_bytes()==data
            assert (objects/row[1]).read_bytes()==data
            print("PASS: original and exact quarantined object; pending scan",flush=True)
            db.close()
            qdb.close()
            db=sqlite3.connect(jobs/"queue.sqlite",timeout=.15)
            qdb=sqlite3.connect(qroot/"quarantine.sqlite",timeout=.15)
            assert handoff.guarded_handoff(guardian,db,df,qdb,qf,request,3,
                source=source,policy=policy,**options)==receipt
            assert qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()[0]==1
            assert guardian.audit(action=handoff.HANDOFF) and guardian.audit(action=STAGE)
            print("PASS: reopened databases, same receipt and Guardian audit",flush=True)
        finally:
            os.close(qf)
            os.close(df)
            qdb.close()
            db.close()
    print("=== R6a PHYSICAL HANDOFF PASS ===")


if __name__=="__main__":
    main()
