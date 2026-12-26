"""Internal acquisition partial storage qualification; no network or release."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
from time import monotonic

from . import library_acquisition_queue as queue
from .library_acquisition_guardian import _check_db_directory, _transaction
from .library_acquisition_state import State
from .library_catalog_guardian import _authorize, _cancelled
from .library_inventory import _mount_id
from .library_quarantine_worker import worker_lease
from .library_volume_handle import pin_volume, mount_id_matches
from .library_volumes import inspect_volume, _UUID

STORAGE = "library.acquisition.storage"
MAX_CHUNK = 1024 * 1024
_MAX_INT = 2**63 - 1
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


@dataclass(frozen=True)
class Checkpoint:
    request_id: str
    volume_uuid: str
    storage_key: str
    device: int
    directory_inode: int
    file_inode: int
    size: int
    sha256: str
    mtime_ns: int
    ctime_ns: int


def _directory_parts(relative_dir):
    if (type(relative_dir) is not str or not 1 <= len(relative_dir) <= 1024
            or any(ord(c) < 32 for c in relative_dir)):
        raise ValueError("Invalid acquisition directory")
    parts = relative_dir.split("/")
    if len(parts) > 32 or any(p in ("", ".", "..") for p in parts):
        raise ValueError("Invalid acquisition directory")
    return parts


def _identity(info):
    return info.st_dev, info.st_ino


def _stamp(info):
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def _walk(root, parts):
    fd = os.dup(root)
    try:
        device = os.fstat(root).st_dev
        mount = _mount_id(root)
        for part in parts:
            following = os.open(part, _DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = following
            if os.fstat(fd).st_dev != device or _mount_id(fd) != mount:
                raise PermissionError("Acquisition directory crosses a mount")
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("Private acquisition directory required")
        yield fd
    finally:
        os.close(fd)


def _check_directory(root, directory, parts, uuid, mountpoint):
    if (not mount_id_matches(root, Path(mountpoint))
            or inspect_volume(uuid, mountpoint)["status"] != "available"):
        raise PermissionError("Acquisition volume unavailable or replaced")
    with _walk(root, parts) as current:
        if (_identity(os.fstat(current)) != _identity(os.fstat(directory))
                or _mount_id(current) != _mount_id(directory)):
            raise PermissionError("Acquisition directory changed")


def _read_checkpoint(db, request_id):
    row = db.execute("""SELECT request_id,volume_uuid,storage_key,device,directory_inode,
        file_inode,size,sha256,mtime_ns,ctime_ns FROM main.acquisition_partials
        WHERE request_id=?""", (request_id,)).fetchone()
    return Checkpoint(*row) if row is not None else None


def _read_metadata(db, request_id, revision, uuid, key, device, directory_inode, *,
                   expected_state=State.TRANSFERRING):
    # The native coordinator may inspect a queued reservation before START.
    # Actual append always uses the default active-state check.
    if expected_state not in (State.QUEUED, State.TRANSFERRING):
        raise ValueError("Invalid acquisition metadata state")
    queue._require_transaction(db)
    if (db.execute("PRAGMA main.synchronous").fetchone()[0] < 2
            or db.execute("PRAGMA main.journal_mode").fetchone()[0] not in
            ("delete", "truncate", "persist", "wal")):
        raise RuntimeError("Durable acquisition database settings required")
    job = queue._get(db, request_id)
    if type(revision) is not int or job.revision != revision or job.state is not expected_state:
        raise PermissionError("Expected acquisition state and revision required")
    if db.execute("SELECT 1 FROM main.acquisition_handoffs WHERE request_id=?", (request_id,)).fetchone():
        raise PermissionError("Completed partial is sealed for handoff")
    previous = _read_checkpoint(db, request_id)
    if previous and (previous.volume_uuid, previous.storage_key, previous.device,
                     previous.directory_inode) != (uuid, key, device, directory_inode):
        raise PermissionError("Partial storage binding changed")
    # Reserve remaining budgets of other retained partials on the same volume.
    # Do not implicitly reclaim reservations for terminal jobs.
    others = 0
    rows = db.execute("""SELECT p.request_id,p.size,j.max_bytes FROM main.acquisition_partials p
        LEFT JOIN main.acquisition_jobs j ON p.request_id=j.request_id
        WHERE (p.volume_uuid=? OR p.device=?) AND p.request_id<>?""",
        (uuid, device, request_id))
    for _, size, budget in rows:
        if type(size) is not int or type(budget) is not int or not 0 <= size <= budget:
            raise RuntimeError("Inconsistent acquisition reservation")
        others += budget - size
    if previous and not 0 <= previous.size <= job.max_bytes:
        raise RuntimeError("Invalid partial size")
    return job, previous, others


def _capacity(directory, required, reserve_bytes):
    stats = os.fstatvfs(directory)
    if (stats.f_frsize <= 0 or not 0 <= stats.f_bavail <= stats.f_blocks
            or stats.f_flag & os.ST_RDONLY
            or stats.f_bavail * stats.f_frsize < required + reserve_bytes):
        raise OSError("Insufficient or unavailable acquisition capacity")


def _check_file(fd, directory, name, device, mount):
    info = os.fstat(fd)
    current = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o7177 or info.st_nlink != 1 or info.st_dev != device
            or _mount_id(fd) != mount or _identity(current) != _identity(info)
            or _stamp(current) != _stamp(info)):
        raise PermissionError("Unsafe or replaced acquisition partial")
    return info


@contextmanager
def _open_partial(directory, name, previous, *, readonly=False):
    if previous is None:
        if readonly:
            raise PermissionError("Verified partial required")
        fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                     os.O_CLOEXEC, 0o600, dir_fd=directory)
    else:
        # O_PATH avoids opening malicious devices/FIFOs before checking type.
        handle = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
        try:
            info = _check_file(handle, directory, name, previous.device, _mount_id(directory))
            if (info.st_ino, *_stamp(info)) != (previous.file_inode, previous.size,
                                               previous.mtime_ns, previous.ctime_ns):
                raise PermissionError("Partial checkpoint identity changed")
            fd = os.open(f"/proc/self/fd/{handle}", (os.O_RDONLY if readonly else os.O_RDWR) | os.O_NONBLOCK | os.O_CLOEXEC)
            try:
                if _identity(os.fstat(fd)) != _identity(info):
                    raise PermissionError("Partial descriptor changed")
            except BaseException:
                os.close(fd)
                raise
        finally:
            os.close(handle)
    try:
        yield fd
    finally:
        os.close(fd)


def guarded_append(guardian, db, db_directory_fd, request_id, revision, *,
                   uuid, mountpoint, relative_dir, expected_offset, data,
                   reserve_bytes, cancelled, timeout_seconds=60):
    """Append at most 1 MiB of trusted-controller fixture bytes, checkpoint durably.

    All workers must cooperate on the DB and storage directory leases. External
    writes can consume capacity; this is conservative admission, not preallocation.
    A crash after a file write but before SQLite commit leaves an unmatched tail:
    refuse subsequent resume rather than silently truncate or overwrite.
    """
    epoch = _authorize(guardian, (STORAGE,))
    with worker_lease(db_directory_fd) as owned:
        return _append_owned(guardian, db, owned, request_id, revision,
            uuid=uuid,mountpoint=mountpoint,relative_dir=relative_dir,
            expected_offset=expected_offset,data=data,reserve_bytes=reserve_bytes,
            cancelled=cancelled,timeout_seconds=timeout_seconds,epoch=epoch,actions=(STORAGE,))


def _append_owned(guardian, db, db_directory_fd, request_id, revision, *,
                   uuid, mountpoint, relative_dir, expected_offset, data,
                   reserve_bytes, cancelled, timeout_seconds, epoch, actions):
    """Private coordinator primitive; caller holds the DB directory lease."""
    if STORAGE not in actions:
        raise PermissionError("Storage permission required")
    queue._validate_id(request_id)
    if (type(uuid) is not str or not _UUID.fullmatch(uuid)
            or type(mountpoint) is not str or not Path(mountpoint).is_absolute()
            or type(data) is not bytes or len(data) > MAX_CHUNK
            or type(expected_offset) is not int or not 0 <= expected_offset <= _MAX_INT
            or type(reserve_bytes) is not int or not 0 <= reserve_bytes <= _MAX_INT
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120):
        raise ValueError("Invalid acquisition storage budget or binding")
    parts = _directory_parts(relative_dir)
    key = hashlib.sha256(json.dumps([uuid, mountpoint, parts],
                                ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()
    deadline = monotonic() + timeout_seconds

    def stopped():
        return cancelled() or monotonic() >= deadline

    def check():
        if _cancelled(guardian, epoch, stopped):
            raise InterruptedError("Acquisition storage interrupted")

    def metadata():
        return _read_metadata(db, request_id, revision, uuid, key, device, directory_inode)

    check()
    _check_db_directory(db, db_directory_fd)
    with pin_volume(uuid, mountpoint) as root, _walk(root, parts) as directory:
        with worker_lease(directory):
            check()
            _check_directory(root, directory, parts, uuid, mountpoint)
            device, directory_inode = _identity(os.fstat(directory))
            job, previous, others = _transaction(guardian, db, actions, metadata,
                cancelled=stopped, epoch=epoch)
            offset = previous.size if previous else 0
            if expected_offset != offset or len(data) > job.max_bytes - offset:
                raise ValueError("Acquisition offset or byte budget mismatch")
            _capacity(directory, others + job.max_bytes - offset, reserve_bytes)
            name = request_id + ".partial"
            check()
            _check_directory(root, directory, parts, uuid, mountpoint)
            with _open_partial(directory, name, previous) as fd:
                mount = _mount_id(directory)
                before = _check_file(fd, directory, name, device, mount)
                if before.st_size != offset:
                    raise RuntimeError("Unexpected partial length")
                digest = hashlib.sha256()
                read = 0
                while read < offset:
                    check()
                    chunk = os.pread(fd, min(MAX_CHUNK, offset-read), read)
                    if not chunk:
                        raise RuntimeError("Partial shortened")
                    digest.update(chunk)
                    read += len(chunk)
                if (previous and (digest.hexdigest() != previous.sha256
                        or _stamp(before) != (previous.size, previous.mtime_ns, previous.ctime_ns))):
                    raise PermissionError("Partial checkpoint digest changed")
                check()
                _check_directory(root, directory, parts, uuid, mountpoint)
                if _stamp(_check_file(fd, directory, name, device, mount)) != _stamp(before):
                    raise PermissionError("Partial changed during verification")
                _capacity(directory, others + job.max_bytes - offset, reserve_bytes)
                view = memoryview(data)
                written = 0
                while view:
                    check()
                    _check_directory(root, directory, parts, uuid, mountpoint)
                    count = os.pwrite(fd, view, offset+written)
                    if count <= 0:
                        raise OSError("Partial write failed")
                    written += count
                    view = view[count:]
                digest.update(data)
                os.fsync(fd)
                os.fsync(directory)
                check()
                _check_directory(root, directory, parts, uuid, mountpoint)
                after = _check_file(fd, directory, name, device, mount)
                if after.st_size != offset + len(data):
                    raise RuntimeError("Unconfirmed acquisition size")
                # Read back the entire durable prefix, not just the caller's
                # bytes. This is bounded by the job budget and deadline.
                actual = hashlib.sha256()
                read = 0
                while read < after.st_size:
                    check()
                    chunk = os.pread(fd, min(MAX_CHUNK, after.st_size-read), read)
                    if not chunk:
                        raise RuntimeError("Partial shortened during readback")
                    actual.update(chunk)
                    read += len(chunk)
                check()
                _check_directory(root, directory, parts, uuid, mountpoint)
                if (actual.digest() != digest.digest()
                        or _stamp(_check_file(fd, directory, name, device, mount)) != _stamp(after)):
                    raise PermissionError("Partial readback not confirmed")
                _capacity(directory, others + job.max_bytes - after.st_size, reserve_bytes)
                result = Checkpoint(request_id, uuid, key, device, directory_inode,
                    after.st_ino, after.st_size, actual.hexdigest(), after.st_mtime_ns, after.st_ctime_ns)

                def publish():
                    if metadata() != (job, previous, others):
                        raise RuntimeError("Acquisition metadata changed")
                    # The pinned file/path were checked immediately before the short
                    # publication lease. Trusted same-UID writers must cooperate.
                    db.execute("""INSERT INTO main.acquisition_partials VALUES(?,?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(request_id) DO UPDATE SET size=excluded.size,sha256=excluded.sha256,
                        mtime_ns=excluded.mtime_ns,ctime_ns=excluded.ctime_ns""",
                        (result.request_id, result.volume_uuid, result.storage_key, result.device,
                         result.directory_inode, result.file_inode, result.size, result.sha256,
                         result.mtime_ns, result.ctime_ns))
                    return result

                return _transaction(guardian, db, actions, publish,
                                    cancelled=stopped, epoch=epoch)
