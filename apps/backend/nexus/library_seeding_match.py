"""Read-only, exact-byte seeding candidate qualification. No sharing authority."""
from contextlib import ExitStack
from dataclasses import dataclass, field
from hashlib import sha256
import os
from pathlib import Path
import stat
from time import monotonic, time

from . import library_acquisition_torrent as torrent
from . import library_seeding_guardian as gates
from . import library_seeding_queue as queue
from .library_acquisition_handoff import _database_identity, _durable
from .library_catalog_guardian import _authorize, _cancelled
from .library_inventory import _mount_id
from .library_seeding_state import State
from .library_volume_handle import pin_volume, mount_id_matches
from .library_volumes import _UUID

LOOKUP = "library.seeding.lookup"
MATCH = "library.seeding.match"
MAX_CANDIDATES = 16
_TIMEOUT = 30
_COLUMNS = ("volume_uuid", "relative_path", "size", "mtime_ns",
            "ctime_ns", "inode", "sha256", "license")
_FORBIDDEN = {b"security", b"quarantine", b"pending", b"incomplete"}


def _parts(path):
    if type(path) is not bytes or not 1 <= len(path) <= 4096 or b"\0" in path:
        raise ValueError("Invalid candidate path")
    parts = tuple(path.split(b"/"))
    if len(parts) > 33 or any(not 1 <= len(p) <= 255 or p in (b".", b"..")
                              or p.lower() in _FORBIDDEN for p in parts):
        raise ValueError("Unsafe candidate path")
    return parts


@dataclass(frozen=True)
class Scope:
    """Trusted controller configuration, never a public request parameter."""
    uuid: str
    mountpoint: str = field(repr=False)
    root: bytes = field(repr=False)

    def __post_init__(self):
        if (type(self.uuid) is not str or not _UUID.fullmatch(self.uuid)
                or type(self.mountpoint) is not str or "\0" in self.mountpoint
                or not self.mountpoint.startswith("/")
                or self.mountpoint == "/" or self.mountpoint.startswith("//")
                or str(Path(self.mountpoint)) != self.mountpoint
                or ".." in Path(self.mountpoint).parts):
            raise ValueError("Invalid configured volume")
        parts = _parts(self.root)
        if not ((parts[0] == b"Library" and len(parts) >= 2)
                or (parts[:2] == (b"Seeding", b"Original") and len(parts) >= 3)):
            raise ValueError("Explicit original-library subdirectory required")

    def candidate_parts(self, path):
        parts = _parts(path)
        if not path.startswith(self.root + b"/"):
            raise PermissionError("Candidate outside configured root")
        return parts


@dataclass(frozen=True)
class Candidate:
    relative_path: bytes = field(repr=False)
    size: int
    mtime_ns: int
    ctime_ns: int
    inode: int


@dataclass(frozen=True)
class Match:
    intent_scope: str
    revision: int
    content_sha256: str
    content_bytes: int
    metainfo_sha256: str
    info_hash: str
    pieces: int
    location_sha256: str
    eligible_for_upload: bool = field(default=False, init=False)


def _catalog_identity(db):
    _durable(db)
    identity = _database_identity(db)
    info = tuple(db.execute("PRAGMA main.table_info(catalog_locations)"))
    if (db.execute("PRAGMA main.user_version").fetchone()[0] != 1
            or tuple(r[1] for r in info) != _COLUMNS
            or tuple(r[5] for r in info) != (1, 2, 0, 0, 0, 0, 0, 0)
            or tuple(r[2] for r in db.execute("PRAGMA main.index_info(catalog_content)"))
            != ("sha256", "size")
            or db.execute("SELECT type FROM main.sqlite_schema WHERE name='catalog_locations'")
            .fetchone() != ("table",)):
        raise RuntimeError("Unsupported catalog schema")
    return identity


def _candidate(scope, row, intent):
    if row is None:
        raise PermissionError("Exact catalog candidate absent")
    path, size, mtime, ctime, inode = row
    scope.candidate_parts(path)
    if (any(type(n) is not int for n in (size, mtime, ctime, inode))
            or size != intent.content_bytes or inode <= 0):
        raise ValueError("Invalid catalog observation")
    return Candidate(path, size, mtime, ctime, inode)


def _rows(catalog, scope, intent, path=None):
    sql = """SELECT relative_path,size,mtime_ns,ctime_ns,inode
        FROM main.catalog_locations {index} WHERE volume_uuid=? AND sha256=? AND size=?
        AND typeof(relative_path)='blob'"""
    args = (scope.uuid, intent.content_sha256, intent.content_bytes)
    if path is not None:
        return (_candidate(scope, catalog.execute(sql.format(index="NOT INDEXED") + " AND relative_path=?",
                           (*args, path)).fetchone(), intent),)
    rows = catalog.execute(sql.format(index="INDEXED BY catalog_content") + """ AND relative_path>=? AND relative_path<?
        ORDER BY relative_path LIMIT ?""",
        (*args, scope.root + b"/", scope.root + b"0", MAX_CANDIDATES + 1)).fetchall()
    if len(rows) > MAX_CANDIDATES:
        raise RuntimeError("Candidate discovery budget exceeded")
    return tuple(_candidate(scope, row, intent) for row in rows)


def _operation(guardian, db, catalog, request_id, revision, scope, actions, cancelled):
    if type(scope) is not Scope or type(revision) is not int or not 0 <= revision < queue.MAX_REVISION:
        raise ValueError("Invalid match request")
    scope.__post_init__()
    epoch = _authorize(guardian, actions)
    deadline = monotonic() + _TIMEOUT
    expiry = None

    def stopped():
        return (_cancelled(guardian, epoch, cancelled) or monotonic() >= deadline
                or (expiry is not None and time() >= expiry))

    def check():
        if stopped():
            raise InterruptedError("Candidate qualification interrupted")

    check()
    catalog_id = _catalog_identity(catalog)
    plan_id = _database_identity(db)
    if catalog_id == plan_id:
        raise ValueError("Expected independent catalog and seeding databases")

    def current():
        queue._require_transaction(db)
        if _database_identity(db) != plan_id:
            raise PermissionError("Plan database identity changed")
        plan = queue._get(db, request_id)
        if (plan.revision != revision or plan.state not in
                (State.PROPOSED, State.PAUSED, State.INTERRUPTED)
                or not time() < plan.intent.expires_at <= time() + queue.MAX_PLAN_AGE):
            raise PermissionError("Inactive current unexpired plan required")
        return plan

    def transaction(fn):
        return gates._metadata_transaction(guardian, db, actions, fn,
                                           cancelled=stopped, epoch=epoch)

    original = transaction(current)
    expiry = original.intent.expires_at

    def query(path=None):
        check()
        if _catalog_identity(catalog) != catalog_id:
            raise PermissionError("Catalog identity changed")
        # Bounded local SQLite work, independent of catalog population.
        # Trusted dedicated connection; this operation owns its progress handler.
        steps = 0
        def progress():
            nonlocal steps
            steps += 1
            return int(steps >= 1000 or stopped())
        catalog.set_progress_handler(progress, 1000)
        try:
            return _rows(catalog, scope, original.intent, path)
        finally:
            catalog.set_progress_handler(None, 0)

    def finish(path, expected, result):
        check()
        if query(path) != expected:
            raise PermissionError("Catalog observation changed")

        def publish():
            if current() != original or _catalog_identity(catalog) != catalog_id:
                raise PermissionError("Plan or catalog changed")
            # For a selected row, recheck the exact primary-key lookup in the
            # short final lease. No file reads or network in this lease.
            if path is not None and _rows(catalog, scope, original.intent, path) != expected:
                raise PermissionError("Catalog observation changed")
            return result

        return transaction(publish)

    return original, query, check, finish


def guarded_find_candidates(guardian, db, catalog, request_id, revision, scope, *, cancelled):
    """Discover at most 16 catalog locations, never scan or open content."""
    _, query, _, finish = _operation(guardian, db, catalog, request_id, revision, scope,
                                     (gates.READ, LOOKUP), cancelled)
    candidates = query()
    return finish(None, candidates, candidates)


def _read_match(scope, candidate, intent, manifest, check):
    parts = scope.candidate_parts(candidate.relative_path)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    with pin_volume(scope.uuid, scope.mountpoint) as root, ExitStack() as stack:
        device, mount = os.fstat(root).st_dev, _mount_id(root)

        def opened(path, flags, **kwargs):
            check()
            fd = os.open(path, flags, **kwargs)
            stack.callback(os.close, fd)
            if os.fstat(fd).st_dev != device or _mount_id(fd) != mount:
                raise PermissionError("Foreign candidate mount")
            return fd

        def walk():
            parent, identities = root, []
            for part in parts[:-1]:
                parent = opened(part, flags, dir_fd=parent)
                identities.append(os.fstat(parent).st_ino)
            return parent, tuple(identities)

        def matches(meta):
            return (stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1
                    and (meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)
                    == (device, candidate.inode, candidate.size,
                        candidate.mtime_ns, candidate.ctime_ns))

        parent, identities = walk()
        handle = opened(parts[-1], os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
        if not matches(os.fstat(handle)):
            raise PermissionError("Candidate is not the cataloged regular exclusive inode")
        fd = opened(f"/proc/self/fd/{handle}", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        if not matches(os.fstat(fd)):
            raise PermissionError("Candidate identity changed")
        digest = sha256()
        offset = 0
        for index in range(len(manifest.hashes)):
            check()
            length = min(manifest.piece_size, manifest.size-offset)
            piece = os.pread(fd, length, offset)
            if len(piece) != length:
                raise PermissionError("Candidate size changed")
            torrent._verify(manifest, index, piece)
            digest.update(piece)
            offset += length
        check()
        if offset != intent.content_bytes or os.pread(fd, 1, offset) or digest.hexdigest() != intent.content_sha256:
            raise PermissionError("Candidate SHA-256 or size mismatch")
        current, now = walk()
        visible = opened(parts[-1], os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=current)
        if (now != identities or not matches(os.fstat(fd)) or not matches(os.fstat(visible))
                or not mount_id_matches(root, Path(scope.mountpoint))):
            raise PermissionError("Candidate path or volume changed")
        check()


def guarded_match_candidate(guardian, db, catalog, request_id, revision, scope, *,
                            relative_path, metainfo, cancelled):
    """Return historical exact-byte evidence, not a reusable FD or authorization."""
    if type(scope) is not Scope:
        raise ValueError("Expected configured scope")
    scope.candidate_parts(relative_path)
    plan, query, check, finish = _operation(guardian, db, catalog, request_id, revision,
                                            scope, (gates.READ, LOOKUP, MATCH), cancelled)
    intent = plan.intent
    manifest = torrent.parse_fixture(metainfo)
    if (not metainfo.startswith(b"d4:infod6:lengthi") or len(manifest.files) != 1
            or manifest.piece_size != torrent.BLOCK or manifest.size != intent.content_bytes
            or sha256(metainfo).hexdigest() != intent.metainfo_sha256):
        raise PermissionError("Metainfo outside exact single-file qualification profile")
    candidates = query(relative_path)
    _read_match(scope, candidates[0], intent, manifest, check)
    location = sha256(scope.uuid.encode("ascii") + b"\0" + scope.mountpoint.encode()
                      + b"\0" + scope.root + b"\0" + relative_path).hexdigest()
    result = Match(intent.scope(), revision, intent.content_sha256, intent.content_bytes,
                   intent.metainfo_sha256, manifest.info_hash.hex(), len(manifest.hashes), location)
    return finish(relative_path, candidates, result)
