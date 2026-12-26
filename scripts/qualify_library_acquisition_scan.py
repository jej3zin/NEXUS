#!/usr/bin/env python3
"""R7c: synthetic loopback acquisition -> confirmed receipt -> scanner -> review.

Run as the normal Launcher user (not sudo or a new user namespace).
The ClamAV executor creates its own isolated user systemd service.
No public peers, real content, or release operations.
"""
import argparse
from contextlib import ExitStack
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from threading import Thread
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"apps/backend"))
from qualify_library_torrent_job import fixture_volume, physical_volume

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_http as http
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_scan as scan
from nexus import library_acquisition_storage as storage
from nexus.library_acquisition_state import State, Event
from nexus.library_quarantine_guardian import STAGE, SCAN, REVIEW, RELEASE
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects
from nexus.library_quarantine_review import (
    initialize_reviews, guarded_review, guarded_evaluate_release, ReviewIntent,
)
from nexus.library_scanner_admission import admission
from nexus.library_scanner_evidence_store import initialize_evidence

STOP=lambda:False
POLICY_ID="r7c-fixture"
EICAR=(b"X5O!P%@AP[4\\PZX54(P^)7CC)7}"
       b"$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*")


def require(condition,label):
    if not condition:
        raise RuntimeError(label)


def idle():
    units=subprocess.check_output(["systemctl","--user","list-units","--all",
        "--plain","--no-legend","nexus-scan-*.service"],text=True,timeout=10)
    require(not units.strip(),"Residual or existing scanner units")
    with admission():
        pass
    print("PASS: scanner idle",flush=True)


def fetch(guardian,db,df,request_id,data):
    digest=hashlib.sha256(data).hexdigest()
    etag='"'+digest+'"'
    served=[]

    class Handler(BaseHTTPRequestHandler):
        protocol_version="HTTP/1.1"
        def setup(self):
            self.request.settimeout(5)
            super().setup()
        def log_message(self,*args):
            pass
        def do_GET(self):
            self.close_connection=True
            if self.path!="/fixture" or self.headers.get("Range") is not None:
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("ETag",etag)
            self.send_header("Connection","close")
            self.end_headers()
            self.wfile.write(data)
            self.wfile.flush()
            served.append(True)

    with HTTPServer(("127.0.0.1",0),Handler) as server:
        server.timeout=8
        source=http.Source(queue.Protocol.HTTP,server.server_port,"/fixture",len(data),digest,etag)
        policy=http.Policy(source.digest,1024,8)
        gates.guarded_enqueue(guardian,db,request_id,source.protocol,source.digest,
                              policy.digest,policy.max_bytes,cancelled=STOP)
        # Trusted fixture controller only. No new production START route.
        with db:
            db.execute("BEGIN IMMEDIATE")
            queue.apply_event(db,request_id,0,Event.START)
        worker=Thread(target=server.handle_request,daemon=True)
        worker.start()
        try:
            result=http.guarded_fetch_fixture(guardian,db,df,request_id,1,
                source=source,policy=policy,cancelled=STOP)
        finally:
            worker.join(15)
        require(not worker.is_alive() and served==[True],"Local HTTP fixture did not terminate")
    require(result.data==data and result.sha256==digest,"Fixture response mismatch")
    return source,policy,result.data


def qualify(root,uuid,mountpoint):
    jobs,partial,qroot,objects=[root/name for name in ("jobs","partial","qdb","quarantine")]
    for folder in (jobs,partial,qroot,objects):
        folder.mkdir(mode=0o700)
    idle()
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
        initialize_evidence(qdb)
        initialize_reviews(qdb)
        guardian=RuntimeGuardian(root/"guardian.sqlite",Policy(allowed=frozenset({
            gates.ENQUEUE,gates.READ,http.QUALIFY,storage.STORAGE,handoff.HANDOFF,
            STAGE,SCAN,REVIEW,RELEASE})))
        kw=dict(policy_id=POLICY_ID,max_bytes=1024,cancelled=STOP)

        for data,expected in ((b"NEXUS R7c harmless fixture","suspicious"),(EICAR,"detected")):
            request=uuid4().hex
            source,policy,body=fetch(guardian,db,df,request,data)
            storage.guarded_append(guardian,db,df,request,1,uuid=uuid,mountpoint=mountpoint,
                relative_dir=str(partial.relative_to(mountpoint)),expected_offset=0,data=body,reserve_bytes=0,cancelled=STOP)
            receipt=handoff.guarded_handoff(guardian,db,df,qdb,qf,request,1,
                source=source,policy=policy,uuid=uuid,mountpoint=mountpoint,
                relative_dir=str(partial.relative_to(mountpoint)),reserve_bytes=0,cancelled=STOP)
            require(receipt.revision==3,"Unexpected handoff receipt")
            state,rev=scan.run_signature_acquisition_scan(guardian,db,df,qdb,qf,receipt,0,**kw)
            require((state.value,rev)==(expected,2),"Unexpected real scanner verdict")
            record=qdb.execute("""SELECT sha256,size,verdict,engine_version,signatures_version
                FROM quarantine_evidence WHERE item_id=? AND revision=?""",(receipt.item_id,rev)).fetchone()
            require(record is not None and record[:3]==(receipt.sha256,receipt.size,expected)
                    and record[4].startswith("cvd:") and ":sha256:" in record[4],
                    "Missing pinned signature evidence")
            review=guarded_review(guardian,qdb,qf,receipt.item_id,rev,
                intent=ReviewIntent.REQUEST_RELEASE,**kw)
            evaluation=guarded_evaluate_release(guardian,qdb,qf,receipt.item_id,rev,
                review_id=review.review_id,**kw)
            require(not evaluation.allowed and evaluation.blocker.value==expected,"Unsafe release evaluation")
            require(queue._get(db,request).state is State.QUARANTINED and
                    queue._get(db,request).revision==receipt.revision,"Acquisition changed after scan")
            name=qdb.execute("SELECT object_name FROM quarantine_objects WHERE item_id=?",
                             (receipt.item_id,)).fetchone()[0]
            require((partial/(request+".partial")).read_bytes()==data and
                    (objects/name).read_bytes()==data,"Stored bytes changed")
            print(f"PASS: {expected}; exact receipt/evidence; blocked release; original preserved",flush=True)
            print(f"Engine: {record[3]}; signatures: {record[4]}",flush=True)
            idle()
        require(qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()==(2,) and
                qdb.execute("SELECT count(*) FROM quarantine_evidence").fetchone()==(2,) and
                qdb.execute("SELECT count(*) FROM quarantine_acquisition_links").fetchone()==(2,) and
                len(list(objects.iterdir()))==2,"Unexpected objects or evidence")
        require(all(guardian.audit(action=action) for action in
                    (gates.READ,SCAN,REVIEW,RELEASE,handoff.HANDOFF)),"Missing Guardian audit")
        print("PASS: two exact receipts, two quarantined objects, two evidence records; Guardian audit",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--data-dir")
    group.add_argument("--fixture-filesystem",action="store_true")
    args=parser.parse_args()
    if args.data_dir:
        parent,uuid,mountpoint=physical_volume(args.data_dir)
    else:
        parent=None
    root=Path(tempfile.mkdtemp(prefix="nexus-r7c-",dir=parent))
    try:
        if args.data_dir:
            qualify(root,uuid,mountpoint)
        else:
            with fixture_volume(root) as (uuid,mountpoint):
                qualify(root,uuid,mountpoint)
        shutil.rmtree(root)
    except BaseException:
        print(f"R7c FAILED; private synthetic evidence retained: {root}",file=sys.stderr,flush=True)
        raise
    if args.data_dir:
        print("=== R7c ACQUISITION SCAN PHYSICAL EXT4 PASS ===")
    else:
        print("NOTE: volume discovery substituted; physical ext4 not qualified")
        print("=== R7c ACQUISITION SCAN FIXTURE PASS ===")


if __name__=="__main__":
    main()
