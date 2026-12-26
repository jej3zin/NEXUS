"""R7e: scan the exact retained native fixture after its service has exited.

This module accepts only the fresh, private synthetic qualification root
created by the R7d host launcher. No production paths or release.
"""
from contextlib import ExitStack
from dataclasses import asdict
import json
import os
from pathlib import Path
import sqlite3
import stat

import qualify_library_torrent_crash as crash
from qualify_library_torrent_isolation import DATA,DIGEST
from qualify_library_acquisition_scan import idle
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_scan as scan
from nexus import library_acquisition_storage as storage
from nexus.library_acquisition_state import State
from nexus.library_quarantine_guardian import SCAN, REVIEW, RELEASE
from nexus.library_quarantine_review import (
    initialize_reviews, guarded_review, guarded_evaluate_release, ReviewIntent,
)
from nexus.library_scanner_evidence_store import initialize_evidence
from nexus.library_scanner_input import verified_input, object_stamp

POLICY_ID="r7e-native-fixture"
STOP=lambda:False
RECORD="native-receipt.json"


def require(condition,message):
    if not condition:
        raise RuntimeError(message)


def root_identity(path):
    info=path.lstat()
    require(path.is_absolute() and path.resolve(strict=True)==path
            and path.name.startswith("nexus-r7e-") and stat.S_ISDIR(info.st_mode)
            and info.st_uid==os.getuid() and info.st_mode&0o077==0,
            "Expected private synthetic R7e root")
    return f"{info.st_dev}:{info.st_ino}"


def check_root(root,identity,*,empty=False,parent=None):
    require(root_identity(root)==identity and (parent is None or root.parent==parent),
            "R7e synthetic root identity changed")
    if empty:
        require(not any(root.iterdir()),"Expected fresh empty R7e root")


def _receipt(receipt):
    require(type(receipt) is handoff.Receipt
            and receipt.request_id==crash.REQUEST and receipt.sha256==DIGEST
            and type(receipt.size) is int and receipt.size==len(DATA)
            and type(receipt.revision) is int and receipt.revision==6,
            "Unexpected native fixture receipt")
    queue._validate_id(receipt.item_id)
    return receipt


def write_receipt(root,receipt):
    """Persist the actual receipt returned by the native controller, once."""
    content=(json.dumps(asdict(_receipt(receipt)),sort_keys=True)+"\n").encode("ascii")
    fd=os.open(root/RECORD,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        require(os.write(fd,content)==len(content),"Incomplete native receipt record")
        os.fsync(fd)
    finally:
        os.close(fd)
    directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _regular(path):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
            and info.st_nlink==1,"Expected owned regular fixture file")
    return info


def read_receipt(root):
    path=root/RECORD
    info=_regular(path)
    require(info.st_size<=1024 and info.st_mode&0o077==0,"Invalid receipt record")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        require(os.fstat(fd)==info,"Receipt record replaced")
        data=os.read(fd,1025)
        require(len(data)==info.st_size,"Receipt record length changed")
    finally:
        os.close(fd)
    return _receipt(handoff.Receipt(**json.loads(data)))


def _open_db(path):
    _regular(path)
    return sqlite3.connect(path.as_uri()+"?mode=rw",uri=True,timeout=.15)


def qualify(root,*,identity,uuid,mountpoint,recheck=lambda:None):
    """Use only the exact receipt and databases created by the native fixture."""
    check_root(root,identity)
    recheck()
    receipt=read_receipt(root)
    idle()
    with ExitStack() as stack:
        jobs=root/"jobs"
        objects=root/"quarantine"
        db=_open_db(jobs/"jobs.sqlite")
        stack.callback(db.close)
        qdb=_open_db(root/"qdb"/"quarantine.sqlite")
        stack.callback(qdb.close)
        df=os.open(jobs,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        stack.callback(os.close,df)
        qf=os.open(objects,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        stack.callback(os.close,qf)
        partial_fd=os.open(root/"partial",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        stack.callback(os.close,partial_fd)
        _regular(root/"guardian.sqlite")
        guardian=RuntimeGuardian(root/"guardian.sqlite",
            Policy(allowed=frozenset({gates.READ,SCAN,REVIEW,RELEASE})))
        queue._check_schema(db)
        handoff._check_link_schema(qdb)
        job=queue._get(db,crash.REQUEST)
        contender=queue._get(db,crash.CONTENDER)
        cp=storage._read_checkpoint(db,crash.REQUEST)
        require((job.state,job.revision,job.protocol,job.source_digest,job.policy_digest)
                ==(State.QUARANTINED,receipt.revision,queue.Protocol.BITTORRENT,
                   crash.FIXTURE.source_digest,crash.FIXTURE.policy_digest)
                and (contender.state,contender.revision)==(State.QUEUED,0)
                and cp is not None and (cp.volume_uuid,cp.size,cp.sha256)==(uuid,len(DATA),DIGEST)
                and qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()==(1,)
                and qdb.execute("SELECT count(*) FROM quarantine_acquisition_links").fetchone()==(1,),
                "Wrong native acquisition database")
        name=qdb.execute("""SELECT o.object_name FROM quarantine_items i
            JOIN quarantine_objects o ON i.id=o.item_id
            WHERE i.id=? AND i.state='pending' AND i.revision=0""",(receipt.item_id,)).fetchone()
        require(name is not None and queue._ID.fullmatch(name[0]) is not None,
                "Native receipt item is not the pending stored object")
        original_name=crash.REQUEST+".partial"
        key=handoff._digest([uuid,mountpoint,storage._directory_parts(
            str((root/"partial").relative_to(mountpoint)))])
        def check_bytes():
            check_root(root,identity)
            recheck()
            directory=os.fstat(partial_fd)
            require((cp.storage_key,cp.device,cp.directory_inode)==(key,directory.st_dev,directory.st_ino)
                    and storage._identity(directory)==storage._identity((root/"partial").lstat())
                    and storage._mount_id(partial_fd)==storage._mount_id(qf),
                    "Retained native directory binding changed")
            with storage._open_partial(partial_fd,original_name,cp,readonly=True) as source, \
                 verified_input(qf,name[0],sha256=DIGEST,size=len(DATA),max_bytes=len(DATA),
                                cancelled=STOP) as destination:
                before=os.fstat(source)
                other=os.fstat(destination)
                require(os.pread(source,len(DATA)+1,0)==os.pread(destination,len(DATA)+1,0)==DATA
                        and object_stamp(storage._check_file(source,partial_fd,original_name,
                                        cp.device,storage._mount_id(partial_fd)))==object_stamp(before)
                        and object_stamp(os.stat(name[0],dir_fd=qf,follow_symlinks=False))==object_stamp(other)
                        and object_stamp(os.fstat(destination))==object_stamp(other),
                        "Retained native content or checkpoint changed")
                return (object_stamp(before),object_stamp(other))
        identity_pair=check_bytes()
        initialize_evidence(qdb)
        initialize_reviews(qdb)
        require(all(qdb.execute("SELECT count(*) FROM "+table).fetchone()==(0,)
                    for table in ("quarantine_evidence","quarantine_reviews",
                                  "quarantine_release_evaluations")),
                "Unexpected existing scanner or review records")
        opts=dict(policy_id=POLICY_ID,max_bytes=len(DATA),cancelled=STOP)
        state,revision=scan.run_signature_acquisition_scan(guardian,db,df,qdb,qf,
                                                           receipt,0,**opts)
        require((state.value,revision)==("suspicious",2),"Unexpected native fixture scanner verdict")
        evidence=qdb.execute("""SELECT sha256,size,verdict,engine_version,signatures_version
            FROM quarantine_evidence WHERE item_id=? AND revision=?""",
            (receipt.item_id,revision)).fetchone()
        require(evidence is not None and evidence[:3]==(DIGEST,len(DATA),"suspicious")
                and evidence[4].startswith("cvd:") and ":sha256:" in evidence[4],
                "Exact pinned scanner evidence missing")
        review=guarded_review(guardian,qdb,qf,receipt.item_id,revision,
                              intent=ReviewIntent.REQUEST_RELEASE,**opts)
        result=guarded_evaluate_release(guardian,qdb,qf,receipt.item_id,revision,
                                        review_id=review.review_id,**opts)
        require(not result.allowed and result.blocker.value=="suspicious","Release boundary failed")
        require(check_bytes()==identity_pair and queue._get(db,crash.REQUEST)==job
                and queue._get(db,crash.CONTENDER)==contender
                and storage._read_checkpoint(db,crash.REQUEST)==cp
                and read_receipt(root)==receipt
                and qdb.execute("SELECT count(*) FROM quarantine_evidence").fetchone()==(1,)
                and qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()==(1,)
                and qdb.execute("SELECT state,revision FROM quarantine_items WHERE id=?",
                                (receipt.item_id,)).fetchone()==("suspicious",2)
                and all(guardian.audit(action=k,decision="allow")
                        for k in (gates.READ,SCAN,REVIEW,RELEASE)),
                "Native receipt or evidence integrity changed")
        print("PASS: exact native receipt from recovered job scanned; original and stored object preserved",flush=True)
        print("Engine:",evidence[3],"Signatures:",evidence[4],flush=True)
        print("PASS: review audited, release blocked, contender unchanged",flush=True)
    idle()
    recheck()
    check_root(root,identity)
