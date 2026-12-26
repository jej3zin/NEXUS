"""Exact-byte fixture handoff. No network, release, or automatic deletion.

Two durable databases are deliberately not treated as a single transaction:
reserve destination -> stage with unique link -> verify stored object -> confirm.
All operations require cooperative exclusive directory ownership.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
from time import monotonic

from . import library_acquisition_queue as queue
from . import library_acquisition_storage as storage
from . import library_acquisition_http as http
from . import library_acquisition_torrent as torrent
from .library_acquisition_guardian import _check_db_directory, _transaction
from .library_acquisition_state import State, Event
from .library_catalog_guardian import _authorize, _cancelled
from .library_inventory import _mount_id
from .library_quarantine_guardian import STAGE
from .library_quarantine_stage import _stage_owned
from .library_quarantine_worker import worker_lease
from .library_scanner_input import verified_input, object_stamp
from .library_volumes import _UUID

HANDOFF = "library.acquisition.handoff"
_ACTIONS = (HANDOFF, STAGE)
_LINK_SCHEMA = """CREATE TABLE quarantine_acquisition_links(
        request_id TEXT PRIMARY KEY,
        binding TEXT NOT NULL CHECK(length(binding)=64),
        item_id TEXT NOT NULL UNIQUE
    ) WITHOUT ROWID"""


@dataclass(frozen=True)
class Receipt:
    request_id: str
    item_id: str
    sha256: str
    size: int
    revision: int


def _digest(record):
    return hashlib.sha256(json.dumps(record, ensure_ascii=True, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()


def _check_link_schema(db):
    row = db.execute("SELECT sql FROM main.sqlite_schema WHERE type='table' AND name='quarantine_acquisition_links'").fetchone()
    if row != (_LINK_SCHEMA,):
        raise RuntimeError("Quarantine handoff schema required")


def initialize_links(db):
    """Explicit setup on a dedicated quarantine DB; never a runtime migration."""
    if db.in_transaction or db.execute("PRAGMA main.user_version").fetchone()[0] != 1:
        raise RuntimeError("Expected initialized idle quarantine database")
    db.execute("BEGIN IMMEDIATE")
    try:
        if not db.execute("SELECT 1 FROM main.sqlite_schema WHERE name='quarantine_objects' AND type='table'").fetchone():
            raise RuntimeError("Quarantine objects not initialized")
        if not db.execute("SELECT 1 FROM main.sqlite_schema WHERE name='quarantine_acquisition_links'").fetchone():
            db.execute(_LINK_SCHEMA)
        _check_link_schema(db)
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _durable(db):
    if (db.in_transaction or db.execute("PRAGMA main.synchronous").fetchone()[0] < 2
            or db.execute("PRAGMA main.journal_mode").fetchone()[0] not in
            ("delete", "truncate", "persist", "wal")
            or db.execute("PRAGMA busy_timeout").fetchone()[0] > 250):
        raise RuntimeError("Idle durable database and short busy timeout required")


def _database_identity(db):
    path = next((row[2] for row in db.execute("PRAGMA database_list") if row[1] == "main"), "")
    if not os.path.isabs(path):
        raise PermissionError("Persistent database required")
    parent = os.stat(os.path.dirname(path), follow_symlinks=False)
    info = os.stat(path, follow_symlinks=False)
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077
            or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1):
        raise PermissionError("Private database required")
    return info.st_dev, info.st_ino


def _expected(job, source, policy):
    if type(source) is http.Source and type(policy) is http.Policy:
        if (job.protocol is not source.protocol or job.source_digest != source.digest
                or policy.source_digest != source.digest or job.policy_digest != policy.digest
                or job.max_bytes != policy.max_bytes or source.size > policy.max_bytes
                or (source.protocol is queue.Protocol.HTTPS) != (policy.ca_sha256 is not None)):
            raise PermissionError("HTTP handoff policy mismatch")
        return source.sha256, source.size, None
    if type(source) is torrent.Fixture and policy is None:
        if (job.protocol is not queue.Protocol.BITTORRENT or job.source_digest != source.source_digest
                or job.policy_digest != source.policy_digest or job.max_bytes != source.max_bytes):
            raise PermissionError("Torrent handoff policy mismatch")
        manifest = torrent.parse_fixture(source.metainfo)
        if len(manifest.files) != 1:
            raise PermissionError("Multi-file handoff is not qualified")
        return source.expected_sha256, manifest.size, manifest
    raise ValueError("Expected a qualified fixture source and policy")


def _verify_partial(fd, size, digest, manifest, check):
    h = hashlib.sha256()
    offset = 0
    step = manifest.piece_size if manifest else storage.MAX_CHUNK
    while offset < size:
        check()
        length = min(step, size-offset)
        data = os.pread(fd, length, offset)
        if len(data) != length:
            raise RuntimeError("Incomplete acquisition partial")
        if manifest:
            torrent._verify(manifest, offset // step, data)
        h.update(data)
        offset += length
    if os.pread(fd, 1, size) or h.hexdigest() != digest:
        raise PermissionError("Acquisition bytes do not match authorized source")


def _linked(db, request_id, binding, digest, size):
    row = db.execute("""SELECT l.binding,l.item_id,i.sha256,i.size,i.source_ref,i.state,o.object_name
        FROM main.quarantine_acquisition_links l
        LEFT JOIN main.quarantine_items i ON i.id=l.item_id
        LEFT JOIN main.quarantine_objects o ON o.item_id=l.item_id
        WHERE l.request_id=?""", (request_id,)).fetchone()
    if row is None:
        return None
    bound, item, actual, length, source_ref, state, name = row
    if (bound != binding or actual != digest or length != size
            or source_ref != "acquisition:"+binding
            or state not in ("pending","scanning","inconclusive","suspicious","detected","clean")
            or not isinstance(item,str) or not queue._ID.fullmatch(item)
            or not isinstance(name,str) or not queue._ID.fullmatch(name)):
        raise PermissionError("Invalid linked quarantine object")
    return item, name


def guarded_handoff(guardian, db, db_directory_fd, quarantine_db, quarantine_fd,
                    request_id, revision, *, source, policy=None, uuid, mountpoint,
                    relative_dir, reserve_bytes, cancelled, timeout_seconds=60):
    """Copy exactly one authorized fixture, retain original, and confirm receipt.

    On cancellation/crash, retain the partial, intent and any staged object.
    Retry the current verifying revision with fresh authorization. A recovered
    interrupted job requires normal requeue/start before retry. A committed
    receipt is idempotent only after its object is reverified.
    """
    epoch = _authorize(guardian, _ACTIONS)
    with worker_lease(db_directory_fd) as owned:
        return _handoff_owned(guardian, db, owned, quarantine_db, quarantine_fd,
            request_id,revision,source=source,policy=policy,uuid=uuid,mountpoint=mountpoint,
            relative_dir=relative_dir,reserve_bytes=reserve_bytes,cancelled=cancelled,
            timeout_seconds=timeout_seconds,epoch=epoch,actions=_ACTIONS)


def _handoff_owned(guardian, db, db_directory_fd, quarantine_db, quarantine_fd,
                   request_id, revision, *, source, policy, uuid, mountpoint,
                   relative_dir, reserve_bytes, cancelled, timeout_seconds, epoch, actions):
    """Private coordinator primitive; caller holds the DB directory lease."""
    if not set(_ACTIONS).issubset(actions):
        raise PermissionError("Handoff and staging permissions required")
    queue._validate_id(request_id)
    if (type(revision) is not int or not 0 <= revision <= queue.MAX_REVISION
            or type(uuid) is not str or not _UUID.fullmatch(uuid)
            or type(mountpoint) is not str or not Path(mountpoint).is_absolute()
            or type(reserve_bytes) is not int or not 0 <= reserve_bytes <= 2**63-1
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120):
        raise ValueError("Invalid handoff binding or budget")
    parts = storage._directory_parts(relative_dir)
    key = _digest([uuid, mountpoint, parts])
    deadline = monotonic()+timeout_seconds

    def stopped():
        return cancelled() or monotonic() >= deadline

    def stop():
        return _cancelled(guardian, epoch, stopped)

    def check():
        if stop():
            raise InterruptedError("Acquisition handoff interrupted")

    def transaction(operation):
        return _transaction(guardian, db, actions, operation, cancelled=stopped, epoch=epoch)

    check()
    _check_db_directory(db, db_directory_fd)
    _durable(db)
    db_identity = _database_identity(db)
    with storage.pin_volume(uuid,mountpoint) as root, storage._walk(root,parts) as directory:
        with worker_lease(directory), worker_lease(quarantine_fd) as destination:
            _durable(quarantine_db)
            _check_link_schema(quarantine_db)
            q_identity = _database_identity(quarantine_db)
            if db_identity == q_identity:
                raise PermissionError("Separate quarantine database required")
            target = _digest([q_identity, storage._identity(os.fstat(destination))])
            device, directory_inode = storage._identity(os.fstat(directory))
            mount = _mount_id(directory)

            def metadata():
                queue._require_transaction(db)
                job = queue._get(db,request_id)
                if job.revision != revision or job.state not in (
                        State.TRANSFERRING, State.VERIFYING, State.QUARANTINED):
                    raise PermissionError("Current active or confirmed acquisition required")
                digest,size,manifest = _expected(job,source,policy)
                cp = storage._read_checkpoint(db,request_id)
                if cp is None or (cp.volume_uuid,cp.storage_key,cp.device,cp.directory_inode,
                                  cp.sha256,cp.size) != (uuid,key,device,directory_inode,digest,size):
                    raise PermissionError("Exact complete checkpoint required")
                binding = _digest([request_id,job.protocol.value,job.source_digest,
                                    job.policy_digest,job.max_bytes,asdict(cp)])
                intent = db.execute("SELECT binding,target,item_id FROM main.acquisition_handoffs WHERE request_id=?",
                                    (request_id,)).fetchone()
                if intent is not None and intent[:2] != (binding,target):
                    raise PermissionError("Reserved handoff destination or checkpoint changed")
                if job.state is State.QUARANTINED:
                    if intent is None or intent[2] is None:
                        raise RuntimeError("Missing confirmed handoff receipt")
                elif intent is not None and intent[2] is not None:
                    raise RuntimeError("Unexpected confirmed handoff receipt")
                return job,cp,binding,intent,manifest

            job,cp,binding,intent,manifest = transaction(metadata)
            name = request_id+".partial"
            storage._check_directory(root,directory,parts,uuid,mountpoint)
            with storage._open_partial(directory,name,cp,readonly=True) as fd:
                def recheck():
                    check()
                    storage._check_directory(root,directory,parts,uuid,mountpoint)
                    info = storage._check_file(fd,directory,name,device,mount)
                    if (info.st_ino,*storage._stamp(info)) != (cp.file_inode,cp.size,cp.mtime_ns,cp.ctime_ns):
                        raise PermissionError("Partial identity changed")
                    if (_database_identity(db),_database_identity(quarantine_db)) != (db_identity,q_identity):
                        raise PermissionError("Database identity changed")
                _verify_partial(fd,cp.size,cp.sha256,manifest,check)
                recheck()

                def reserve():
                    if metadata() != (job,cp,binding,intent,manifest):
                        raise RuntimeError("Acquisition metadata changed")
                    if job.state is State.QUARANTINED:
                        return job
                    needed = 2 if job.state is State.TRANSFERRING else 1
                    if job.revision + needed >= queue.MAX_REVISION:
                        raise RuntimeError("Insufficient handoff revision budget")
                    if intent is None:
                        db.execute("INSERT INTO main.acquisition_handoffs VALUES(?,?,?,NULL)",
                                   (request_id,binding,target))
                    return (queue.apply_event(db,request_id,job.revision,Event.TRANSFER_FINISHED)
                            if job.state is State.TRANSFERRING else job)

                active = transaction(reserve)
                linked = _linked(quarantine_db,request_id,binding,cp.sha256,cp.size)
                if active.state is State.QUARANTINED:
                    if linked is None or linked[0] != intent[2]:
                        raise RuntimeError("Confirmed quarantine link missing or changed")
                elif linked is None:
                    recheck()
                    _stage_owned(guardian,quarantine_db,fd,destination,"acquisition:"+binding,
                        max_bytes=cp.size,reserve_bytes=reserve_bytes,cancelled=stopped,
                        timeout_seconds=timeout_seconds,epoch=epoch,
                        acquisition_link=(request_id,binding),expected=(cp.sha256,cp.size),actions=actions)
                    linked = _linked(quarantine_db,request_id,binding,cp.sha256,cp.size)
                    if linked is None:
                        raise RuntimeError("Missing staged acquisition link")
                item,object_name = linked
                with verified_input(destination,object_name,sha256=cp.sha256,size=cp.size,
                        max_bytes=cp.size,cancelled=stop,timeout_seconds=timeout_seconds) as stored:
                    stamp = object_stamp(os.fstat(stored))
                    recheck()
                    if (_mount_id(stored) != _mount_id(destination)
                            or object_stamp(os.stat(object_name,dir_fd=destination,follow_symlinks=False)) != stamp):
                        raise PermissionError("Quarantine object changed")

                    def confirm():
                        queue._require_transaction(db)
                        info = storage._check_file(fd,directory,name,device,mount)
                        if (info.st_ino,*storage._stamp(info)) != (cp.file_inode,cp.size,cp.mtime_ns,cp.ctime_ns):
                            raise PermissionError("Partial changed before confirmation")
                        if (queue._get(db,request_id) != active or storage._read_checkpoint(db,request_id) != cp
                                or _linked(quarantine_db,request_id,binding,cp.sha256,cp.size) != linked
                                or object_stamp(os.fstat(stored)) != stamp
                                or object_stamp(os.stat(object_name,dir_fd=destination,follow_symlinks=False)) != stamp):
                            raise RuntimeError("Handoff changed before confirmation")
                        expected = (binding,target,item if active.state is State.QUARANTINED else None)
                        if db.execute("SELECT binding,target,item_id FROM main.acquisition_handoffs WHERE request_id=?",
                                      (request_id,)).fetchone() != expected:
                            raise RuntimeError("Handoff intent changed")
                        if active.state is State.QUARANTINED:
                            return active
                        db.execute("UPDATE main.acquisition_handoffs SET item_id=? WHERE request_id=?",
                                   (item,request_id))
                        return queue._apply_event(db,request_id,active.revision,Event.QUARANTINE_CONFIRMED)

                    final = transaction(confirm)
                    return Receipt(request_id,item,cp.sha256,cp.size,final.revision)
