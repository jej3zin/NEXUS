"""Internal single-file native torrent fixture coordinator.

No public transport, arbitrary command, endpoint or default grant. The trusted
qualification launcher owns the isolated process and joins all its workers
before returning. The independent relay attests exact incoming fixture bytes;
the worker's output must match them before durable storage and quarantine.
"""
import hashlib
import os
from pathlib import Path
import threading
from time import monotonic

from dataclasses import asdict
from . import library_acquisition_handoff as handoff
from . import library_acquisition_queue as queue
from . import library_acquisition_storage as storage
from . import library_acquisition_torrent as torrent
from .library_acquisition_guardian import _check_db_directory, _transaction
from .library_acquisition_state import State, Event
from .library_catalog_guardian import _authorize, _cancelled
from .library_inventory import _mount_id
from .library_quarantine_worker import worker_lease
from .library_torrent_relay_guardian import QUALIFY
from .library_torrent_wire_relay import relay_bound_native_fixture
from .library_torrent_wire_policy import verified_prefix, WireRejected
from .library_volumes import _UUID

NATIVE = "library.acquisition.torrent.native.fixture"
ACTIONS = (NATIVE, QUALIFY, storage.STORAGE, *handoff._ACTIONS)
MAX_PAYLOAD = 512*1024


def guarded_native_job(guardian, db, db_directory_fd, quarantine_db, quarantine_fd,
                       request_id, revision, *, fixture, run_worker, uuid, mountpoint,
                       relative_dir, reserve_bytes, cancelled, timeout_seconds=90):
    """Admit an exact queued fixture; own the queue lease through all phases.

    run_worker(relay, stop, prefix, checkpoint) is trusted internal fixture code, not an external
    callback: it owns process/transport teardown and returns bounded bytes only
    after that teardown. relay(engine, peer) can be used exactly once and is
    bound to this immutable job, peer and epoch. checkpoint() publishes only
    a proper contiguous verified prefix, on the owner thread before revocation.
    On failure, no automatic
    restart: explicit recovery/requeue or R6a handoff retry is required.
    """
    queue._validate_id(request_id)
    if (type(fixture) is not torrent.Fixture or not callable(run_worker)
            or type(revision) is not int or not 0 <= revision < queue.MAX_REVISION
            or type(uuid) is not str or not _UUID.fullmatch(uuid)
            or type(mountpoint) is not str or not Path(mountpoint).is_absolute()
            or type(reserve_bytes) is not int or not 0 <= reserve_bytes <= 2**63-1
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120):
        raise ValueError("Invalid native fixture job")
    manifest = torrent.parse_fixture(fixture.metainfo)
    if (not fixture.metainfo.startswith(b"d4:infod6:lengthi")
            or len(manifest.files) != 1 or manifest.piece_size != torrent.BLOCK
            or not 1 <= manifest.size <= MAX_PAYLOAD
            or fixture.max_bytes > MAX_PAYLOAD):
        raise PermissionError("Only bounded, single-file, one-block-piece native fixtures qualified")
    pieces = tuple(min(torrent.BLOCK, manifest.size-i*torrent.BLOCK)
                   for i in range(len(manifest.hashes)))
    parts = storage._directory_parts(relative_dir)
    key = handoff._digest([uuid,mountpoint,parts])
    epoch = _authorize(guardian,ACTIONS)
    deadline = monotonic()+timeout_seconds
    closing = threading.Event()

    def stopped():
        return closing.is_set() or cancelled() or monotonic() >= deadline

    def stop():
        return _cancelled(guardian,epoch,stopped)

    def check():
        if stop():
            raise InterruptedError("Native fixture job interrupted")

    def transaction(operation):
        return _transaction(guardian,db,ACTIONS,operation,cancelled=stopped,epoch=epoch)

    check()
    with worker_lease(db_directory_fd) as owned:
        _check_db_directory(db,owned)
        handoff._durable(db)
        handoff._durable(quarantine_db)
        handoff._check_link_schema(quarantine_db)
        database = handoff._database_identity(db)
        qdatabase = handoff._database_identity(quarantine_db)
        if database == qdatabase:
            raise PermissionError("Separate quarantine database required")
        with storage.pin_volume(uuid,mountpoint) as root, storage._walk(root,parts) as directory:
            device,inode = storage._identity(os.fstat(directory))
            qdir = storage._identity(os.fstat(quarantine_fd))
            target = handoff._digest([qdatabase,qdir])

            def recheck():
                check()
                storage._check_directory(root,directory,parts,uuid,mountpoint)
                if (database != handoff._database_identity(db)
                        or qdatabase != handoff._database_identity(quarantine_db)
                        or qdir != storage._identity(os.fstat(quarantine_fd))):
                    raise PermissionError("Native job destination changed")

            def plan():
                queue._require_transaction(db)
                job = queue._get(db,request_id)
                if (job.state is not State.QUEUED or job.revision != revision
                        or revision+3 >= queue.MAX_REVISION):
                    raise PermissionError("Exact queued job and revision budget required")
                digest,size,_ = handoff._expected(job,fixture,None)
                cp = storage._read_checkpoint(db,request_id)
                intent = db.execute("SELECT binding,target,item_id FROM main.acquisition_handoffs WHERE request_id=?",
                                    (request_id,)).fetchone()
                if cp is not None and (
                        (cp.volume_uuid,cp.storage_key,cp.device,cp.directory_inode) != (uuid,key,device,inode)
                        or not 0 <= cp.size <= size):
                    raise PermissionError("Native job checkpoint binding mismatch")
                if intent is not None:
                    if cp is None or cp.size != size or cp.sha256 != digest:
                        raise PermissionError("Native job reserved handoff checkpoint mismatch")
                    binding = handoff._digest([request_id,job.protocol.value,job.source_digest,
                                               job.policy_digest,job.max_bytes,asdict(cp)])
                    if intent != (binding,target,None):
                        raise PermissionError("Native job reserved handoff mismatch")
                if intent is None:
                    _,_,others = storage._read_metadata(db,request_id,revision,uuid,key,device,inode,
                                                        expected_state=State.QUEUED)
                else:
                    others = 0
                return job,cp,intent,others

            # Refuse an unavailable/unsafe new destination before opening sockets.
            # This is admission rather than preallocation; append/handoff recheck.
            with worker_lease(directory), worker_lease(quarantine_fd):
                recheck()
                storage._capacity(quarantine_fd,manifest.size,reserve_bytes)
                queued,cp,intent,others = transaction(plan)
                offset = cp.size if cp else 0
                prefix = b""
                if intent is None:
                    storage._capacity(directory,others+queued.max_bytes-offset,reserve_bytes)
                name = request_id+".partial"
                if cp is None:
                    try:
                        os.stat(name,dir_fd=directory,follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        raise PermissionError("Unmatched partial retained")
                else:
                    # Preflight exact checkpoint file (not merely stored hash),
                    # including a reserved handoff. Refuse before START.
                    with storage._open_partial(directory,name,cp,readonly=True) as fd:
                        info = storage._check_file(fd,directory,name,device,_mount_id(directory))
                        data = os.pread(fd,cp.size+1,0)
                        if (len(data) != cp.size or hashlib.sha256(data).hexdigest() != cp.sha256
                                or storage._stamp(storage._check_file(fd,directory,name,device,_mount_id(directory)))
                                   != storage._stamp(info)):
                            raise PermissionError("Native job prefix changed")
                        prefix = data
                        try:
                            verified_prefix(prefix,pieces,manifest.hashes)
                        except WireRejected as exc:
                            raise PermissionError("Native checkpoint is not complete verified pieces") from exc
                        if offset == manifest.size and cp.sha256 != fixture.expected_sha256:
                            raise PermissionError("Complete checkpoint digest mismatch")

                # Do not consume START on rejected recovery files. Hold all
                # cooperating leases and compare the exact queued plan again
                # under the same Guardian epoch before committing the event.
                recheck()
                def admit():
                    if plan() != (queued,cp,intent,others):
                        raise RuntimeError("Native job admission metadata changed")
                    return queue.apply_event(db,request_id,revision,Event.START)
                active = transaction(admit)
            if intent is None and len(prefix) != manifest.size:
                lock = threading.Lock()
                attempted = False
                received = None
                observed = prefix
                durable = prefix
                controller = threading.get_ident()
                worker_open = True

                def observe(candidate):
                    nonlocal observed
                    with lock:
                        if not worker_open or not candidate.startswith(observed):
                            raise PermissionError("Native relay progress changed")
                        observed = candidate

                def persist(candidate):
                    nonlocal durable
                    recheck()
                    if not candidate.startswith(durable):
                        raise PermissionError("Native checkpoint progress changed")
                    if len(candidate) == len(durable):
                        return len(durable)
                    saved = storage._append_owned(guardian,db,owned,request_id,active.revision,
                        uuid=uuid,mountpoint=mountpoint,relative_dir=relative_dir,
                        expected_offset=len(durable),data=candidate[len(durable):],reserve_bytes=reserve_bytes,
                        cancelled=stopped,timeout_seconds=timeout_seconds,epoch=epoch,actions=ACTIONS)
                    if (saved.size,saved.sha256) != (len(candidate),hashlib.sha256(candidate).hexdigest()):
                        raise RuntimeError("Native checkpoint mismatch")
                    durable = candidate
                    return len(durable)

                def checkpoint():
                    """Trusted owner-thread poll; no bytes or offsets supplied by worker."""
                    if threading.get_ident() != controller:
                        raise PermissionError("Native checkpoint must run on owner thread")
                    with lock:
                        if not worker_open:
                            raise PermissionError("Native worker session closed")
                        # A complete checkpoint is published only after the
                        # whole digest and independently read worker match.
                        candidate = observed[:manifest.size-pieces[-1]]
                    return persist(candidate)

                def relay(engine,peer):
                    nonlocal attempted,received
                    try:
                        with lock:
                            if attempted or not worker_open:
                                raise PermissionError("Native fixture relay already used")
                            attempted=True
                        check()
                        result = relay_bound_native_fixture(engine,peer,
                            info_hash=manifest.info_hash,piece_lengths=pieces,
                            piece_hashes=manifest.hashes,peer_id=fixture.peer_id,
                            sha256=fixture.expected_sha256,cancelled=stop,
                            timeout_seconds=min(fixture.timeout_seconds,max(.001,deadline-monotonic())),
                            max_bytes=min(1048576,2*(manifest.size-offset)+65536),
                            prefix=prefix,progress=observe)
                        with guardian.authorized_publication(epoch,ACTIONS):
                            if stopped():
                                raise InterruptedError("Native fixture relay interrupted")
                            with lock:
                                if not worker_open:
                                    raise PermissionError("Native worker returned before relay teardown")
                                received=result
                    finally:
                        try:
                            engine.close()
                        finally:
                            peer.close()

                try:
                    recheck()
                    try:
                        output = run_worker(relay,stop,prefix,checkpoint)
                    finally:
                        with lock:
                            worker_open=False
                    check()
                    with lock:
                        if type(output) is not bytes or received is None or output != received:
                            raise PermissionError("Native output lacks exact completed relay witness")
                    if (len(output) != manifest.size
                            or hashlib.sha256(output).hexdigest() != fixture.expected_sha256
                            or not output.startswith(prefix)):
                        raise PermissionError("Native output or saved prefix mismatch")
                    persist(output)
                except BaseException:
                    closing.set()
                    raise
            recheck()
            return handoff._handoff_owned(guardian,db,owned,quarantine_db,quarantine_fd,
                request_id,active.revision,source=fixture,policy=None,uuid=uuid,mountpoint=mountpoint,
                relative_dir=relative_dir,reserve_bytes=reserve_bytes,cancelled=stopped,
                timeout_seconds=timeout_seconds,epoch=epoch,actions=ACTIONS)
