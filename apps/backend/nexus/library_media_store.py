"""Internal guarded SRT sidecar storage. No production grants or playback."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass, field
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from time import monotonic
from uuid import uuid4

from .guardian import Decision
from .library_acquisition_storage import _capacity, _walk, _check_directory
from .library_catalog_guardian import _authorize, _cancelled
from .library_inventory import _mount_id, InventoryEntry
from .library_quarantine_worker import worker_lease
from .library_volume_handle import pin_volume
from .library_volumes import _UUID
from . import library_media_subtitles as subtitles

READ = "library.media.source.read"
PUBLISH = "library.media.derivative.publish"
ELIGIBILITY = "library.media.source.eligibility.approve"
REVIEW_APPROVAL = "library.media.translation.review.approve"
INSPECT = "library.media.derivative.inspect"
RECOVER = "library.media.derivative.recover"
_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_PATH = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC
_HASH = re.compile(r"[a-f0-9]{64}", re.ASCII)
_PENDING = re.compile(r"\.pending-[a-f0-9]{32}", re.ASCII)
_FORBIDDEN = {"security", "quarantine", "pending", "incomplete", "derivatives"}
_CHUNK = 64 * 1024
_MAX_MANIFEST = 4096
_MAX_INVENTORY = 1024
_ACTIONS = (READ, PUBLISH)


def _parts(path):
    if type(path) is not str or not 1 <= len(path) <= 1024 or any(ord(c) < 32 for c in path):
        raise ValueError("Invalid relative media path")
    parts = tuple(path.split("/"))
    if len(parts) > 32 or any(p in ("", ".", "..") or len(os.fsencode(p)) > 255 for p in parts):
        raise ValueError("Unsafe media path")
    return parts


def _digest(value):
    if type(value) is not str or not _HASH.fullmatch(value):
        raise ValueError("Expected exact SHA-256")
    return value


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _sha(data):
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Scope:
    """Trusted controller config, never inferred from a model or public request."""
    uuid: str
    mountpoint: str = field(repr=False)
    source_root: str = field(repr=False)
    store_root: str = field(repr=False)
    reserve_bytes: int = 64 * 1024 * 1024

    def __post_init__(self):
        if (type(self.uuid) is not str or not _UUID.fullmatch(self.uuid)
                or type(self.mountpoint) is not str or not self.mountpoint.startswith("/")
                or self.mountpoint in ("/", "//") or self.mountpoint.startswith("//")
                or str(Path(self.mountpoint)) != self.mountpoint
                or ".." in Path(self.mountpoint).parts or "\0" in self.mountpoint
                or type(self.reserve_bytes) is not int or not 0 <= self.reserve_bytes <= 2**63-1):
            raise ValueError("Invalid media scope")
        source, store = _parts(self.source_root), _parts(self.store_root)
        if (len(source) < 2 or source[0] != "Library"
                or any(p.casefold() in _FORBIDDEN for p in source)
                or len(store) < 3 or store[:2] != ("Library", "Derivatives")
                or any(p.casefold() in _FORBIDDEN for p in store[2:])):
            raise ValueError("Separate explicit original and derivative roots required")

    def source_parts(self, entry):
        if type(entry) is not InventoryEntry or type(entry.path) is not bytes:
            raise ValueError("Expected trusted inventoried subtitle")
        parts = _parts(os.fsdecode(entry.path))
        root = _parts(self.source_root)
        if (parts[:len(root)] != root or len(parts) <= len(root)
                or any(p.casefold() in _FORBIDDEN for p in parts)
                or not parts[-1].lower().endswith(".srt")
                or any(type(n) is not int for n in
                       (entry.size, entry.inode, entry.mtime_ns, entry.ctime_ns))
                or not 1 <= entry.size <= subtitles.MAX_BYTES or entry.inode <= 0):
            raise PermissionError("Source outside eligible bounded SRT scope")
        return parts


@dataclass(frozen=True)
class Intent:
    entry: InventoryEntry = field(repr=False)
    source_sha256: str
    output_sha256: str
    eligibility_evidence_sha256: str
    source_language_claim: str
    review_evidence_sha256: str | None = None

    def validate(self, scope):
        scope.source_parts(self.entry)
        for digest in (self.source_sha256, self.output_sha256, self.eligibility_evidence_sha256):
            _digest(digest)
        if self.review_evidence_sha256 is not None:
            _digest(self.review_evidence_sha256)
        if (type(self.source_language_claim) is not str
                or not subtitles._LANGUAGE.fullmatch(self.source_language_claim)):
            raise ValueError("Invalid source language claim")

    def approval_scope(self, scope):
        scope.__post_init__()
        self.validate(scope)
        e = self.entry
        fields = [
            scope.uuid, scope.mountpoint, scope.source_root, scope.store_root,
            scope.reserve_bytes, e.path.hex(), e.size, e.inode, e.mtime_ns,
            e.ctime_ns, self.source_sha256, self.output_sha256,
            self.eligibility_evidence_sha256, self.source_language_claim, "pt-BR"
        ]
        if self.review_evidence_sha256 is not None:
            return "library.media.derivative.review.v1:" + _sha(_json(fields+[self.review_evidence_sha256]))
        return "library.media.derivative.v1:" + _sha(_json(fields))


@dataclass(frozen=True)
class Version:
    version_id: str
    source_sha256: str
    output_sha256: str
    cue_count: int
    review_required: bool = field(default=True, init=False)
    production_qualified: bool = field(default=False, init=False)


@dataclass(frozen=True)
class Pending:
    names: tuple[str, ...]
    complete: bool


def _check(guardian, epoch, cancelled, deadline):
    if _cancelled(guardian, epoch, cancelled) or monotonic() >= deadline:
        raise InterruptedError("Media operation interrupted or revoked")


def _mount(fd, root):
    if os.fstat(fd).st_dev != os.fstat(root).st_dev or _mount_id(fd) != _mount_id(root):
        raise PermissionError("Media path crosses mount")


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _source_matches(info, root, entry):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and _stamp(info) == (os.fstat(root).st_dev, entry.inode, entry.size,
                                 entry.mtime_ns, entry.ctime_ns))


@contextmanager
def _source(root, parts, entry):
    with ExitStack() as stack:
        parent = root
        identities = []
        for part in parts[:-1]:
            parent = os.open(part, _DIR, dir_fd=parent)
            stack.callback(os.close, parent)
            _mount(parent, root)
            identities.append(os.fstat(parent).st_ino)
        handle = os.open(parts[-1], _PATH, dir_fd=parent)
        stack.callback(os.close, handle)
        _mount(handle, root)
        if not _source_matches(os.fstat(handle), root, entry):
            raise PermissionError("Source identity or type changed")
        fd = os.open(f"/proc/self/fd/{handle}", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        stack.callback(os.close, fd)
        _mount(fd, root)
        if not _source_matches(os.fstat(fd), root, entry):
            raise PermissionError("Source changed before read")
        yield fd, tuple(identities)


def _read(fd, limit, check):
    output = bytearray()
    while True:
        check()
        piece = os.pread(fd, min(_CHUNK, limit + 1 - len(output)), len(output))
        if not piece:
            return bytes(output)
        output.extend(piece)
        if len(output) > limit:
            raise ValueError("Media file exceeds byte budget")


def _read_source(fd, root, intent, check):
    data = _read(fd, intent.entry.size, check)
    if (len(data) != intent.entry.size or _sha(data) != intent.source_sha256
            or not _source_matches(os.fstat(fd), root, intent.entry)):
        raise PermissionError("Source digest or identity changed")
    return data


def _manifest_fields(scope, intent, cue_count):
    fields = {"schema": 1, "intent": intent.approval_scope(scope),
              "source_sha256": intent.source_sha256,
              "output_sha256": intent.output_sha256,
              "eligibility_evidence_sha256": intent.eligibility_evidence_sha256,
              "source_language_claim": intent.source_language_claim,
              "target_language": "pt-BR", "cue_count": cue_count,
              "review_required": True, "producer": "nexus-srt-proposal-v1"}
    if intent.review_evidence_sha256 is not None:
        fields.update(schema=2, review_evidence_sha256=intent.review_evidence_sha256,
                      producer="nexus-srt-reviewed-proposal-v1")
    return _json(fields)


def _manifest(scope, intent, result):
    return _manifest_fields(scope, intent, result.cue_count)


def _write(directory, name, data, check):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=directory)
    try:
        view = memoryview(data)
        while view:
            check()
            count = os.write(fd, view[:_CHUNK])
            if count <= 0:
                raise OSError("Short media write")
            view = view[count:]
        os.fsync(fd)
    finally:
        os.close(fd)


def _read_private(directory, name, limit, check):
    handle = os.open(name, _PATH, dir_fd=directory)
    try:
        before = os.fstat(handle)
        _mount(handle, directory)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid()
                or before.st_mode & 0o7177 or before.st_nlink != 1
                or not 1 <= before.st_size <= limit):
            raise PermissionError("Invalid private derivative file")
        fd = os.open(f"/proc/self/fd/{handle}", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            if _stamp(os.fstat(fd)) != _stamp(before):
                raise PermissionError("Derivative identity changed")
            data = _read(fd, limit, check)
            if (len(data) != before.st_size or _stamp(os.fstat(fd)) != _stamp(before)
                    or _stamp(os.stat(name, dir_fd=directory, follow_symlinks=False)) != _stamp(before)):
                raise PermissionError("Derivative changed")
            return data
        finally:
            os.close(fd)
    finally:
        os.close(handle)


def _bundle_identity(directory, name):
    with _walk(directory, (name,)) as child:
        return (_stamp(os.fstat(child)),
                _stamp(os.stat("manifest.json", dir_fd=child, follow_symlinks=False)),
                _stamp(os.stat("subtitle.srt", dir_fd=child, follow_symlinks=False)))


def _bundle(directory, name, scope, intent, check):
    with _walk(directory, (name,)) as child:
        # Exactly two names; bound enumeration, never follow extras.
        with os.scandir(child) as entries:
            names = []
            for entry in entries:
                check()
                if len(names) == 2:
                    raise PermissionError("Unexpected derivative bundle content")
                names.append(entry.name)
        if set(names) != {"manifest.json", "subtitle.srt"}:
            raise PermissionError("Incomplete derivative bundle")
        manifest = _read_private(child, "manifest.json", _MAX_MANIFEST, check)
        content = _read_private(child, "subtitle.srt", subtitles.MAX_BYTES, check)
        cues = subtitles.parse_srt(content)
        if _sha(content) != intent.output_sha256:
            raise PermissionError("Stored derivative hash mismatch")
        expected = _manifest_fields(scope, intent, len(cues))
        if manifest != expected:
            raise PermissionError("Stored derivative provenance mismatch")
        return Version(_sha(manifest), intent.source_sha256, intent.output_sha256, len(cues))


def _publish_noreplace(directory, pending, version):
    # Kernel-level no-clobber even if an unexpected target appears after the
    # cooperative check. Unsupported libc/filesystem fails closed, no fallback.
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(directory, os.fsencode(pending), directory, os.fsencode(version), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def guarded_publish(guardian, scope, intent, proposals, *, approval, cancelled, review_approval=None):
    """One-use eligibility approval for exact intent; no automatic release.

    Trusted controller must establish source eligibility independently; the
    evidence digest records its reference, not proof of a clean scan/license.
    """
    if type(scope) is not Scope or type(intent) is not Intent:
        raise ValueError("Expected trusted media configuration")
    approval_scope = intent.approval_scope(scope)
    parts = scope.source_parts(intent.entry)
    if type(approval) is not str or not 1 <= len(approval) <= 256:
        raise PermissionError("Independent source approval required")
    reviewed = intent.review_evidence_sha256 is not None
    if reviewed != (review_approval is not None) or (reviewed and
            (type(review_approval) is not str or not 1 <= len(review_approval) <= 256)):
        raise PermissionError("Exact independent translation review approval required")
    deadline = monotonic() + 30
    with guardian.lock:
        epoch = _authorize(guardian, _ACTIONS)
        if guardian.policy.evaluate(ELIGIBILITY) != Decision.APPROVAL_REQUIRED:
            raise PermissionError("Explicit eligibility approval policy required")
        if reviewed:
            if guardian.policy.evaluate(REVIEW_APPROVAL) != Decision.APPROVAL_REQUIRED:
                raise PermissionError("Explicit review approval policy required")
            guardian.require(REVIEW_APPROVAL, scope=approval_scope, approval=review_approval)
        guardian.require(ELIGIBILITY, scope=approval_scope, approval=approval)
        if guardian.epoch != epoch:
            raise PermissionError("Publication authorization revoked")
    def check():
        _check(guardian, epoch, cancelled, deadline)
    check()
    store = _parts(scope.store_root)
    with pin_volume(scope.uuid, scope.mountpoint) as root, _walk(root, store) as directory:
        with worker_lease(directory), _source(root, parts, intent.entry) as (source, identities):
            _check_directory(root, directory, store, scope.uuid, scope.mountpoint)
            data = _read_source(source, root, intent, check)
            result = subtitles.derive_ptbr(data, proposals, source_language_claim=intent.source_language_claim)
            if result.output_sha256 != intent.output_sha256:
                raise PermissionError("Proposal outside approved exact output")
            manifest = _manifest(scope, intent, result)
            version = _sha(manifest)
            check()
            try:
                os.stat(version, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError("Immutable version already exists")
            _capacity(directory, len(manifest) + len(result.output), scope.reserve_bytes)
            _check_directory(root, directory, store, scope.uuid, scope.mountpoint)
            check()
            pending = ".pending-" + uuid4().hex
            os.mkdir(pending, mode=0o700, dir_fd=directory)
            # Never auto-delete incomplete evidence or a published version.
            with _walk(directory, (pending,)) as child:
                _write(child, "subtitle.srt", result.output, check)
                _write(child, "manifest.json", manifest, check)
                os.fsync(child)
            os.fsync(directory)
            pending_identity = _bundle_identity(directory, pending)
            receipt = _bundle(directory, pending, scope, intent, check)
            if receipt.version_id != version or _bundle_identity(directory, pending) != pending_identity:
                raise PermissionError("Unexpected staged bundle")
            # Second complete source hash outside the short publication lease.
            _read_source(source, root, intent, check)
            with guardian.authorized_publication(epoch, _ACTIONS):
                check()
                if (guardian.policy.evaluate(ELIGIBILITY) != Decision.APPROVAL_REQUIRED
                        or (reviewed and guardian.policy.evaluate(REVIEW_APPROVAL) != Decision.APPROVAL_REQUIRED)):
                    raise PermissionError("Approval policy changed")
                _check_directory(root, directory, store, scope.uuid, scope.mountpoint)
                with _source(root, parts, intent.entry) as (_, visible):
                    if visible != identities or not _source_matches(os.fstat(source), root, intent.entry):
                        raise PermissionError("Source path changed before publication")
                if _bundle_identity(directory, pending) != pending_identity:
                    raise PermissionError("Staging bundle changed")
                # Cooperative trusted-directory lease serializes publishers.
                # Refuse every pre-existing target (even empty or a symlink).
                try:
                    os.stat(version, dir_fd=directory, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise FileExistsError("Immutable version already exists")
                check()
                _publish_noreplace(directory, pending, version)
                os.fsync(directory)
            return receipt


def guarded_inspect(guardian, scope, intent, version_id, *, cancelled):
    """Historical structural integrity only; never permission to play or share."""
    if type(scope) is not Scope or type(intent) is not Intent:
        raise ValueError("Expected trusted media configuration")
    intent.approval_scope(scope)
    _digest(version_id)
    epoch = _authorize(guardian, (INSPECT,))
    deadline = monotonic() + 30
    def check():
        _check(guardian, epoch, cancelled, deadline)
    check()
    store = _parts(scope.store_root)
    with pin_volume(scope.uuid, scope.mountpoint) as root, _walk(root, store) as directory:
        with worker_lease(directory):
            _check_directory(root, directory, store, scope.uuid, scope.mountpoint)
            identity = _bundle_identity(directory, version_id)
            result = _bundle(directory, version_id, scope, intent, check)
            if result.version_id != version_id or _bundle_identity(directory, version_id) != identity:
                raise PermissionError("Version identity mismatch")
            with guardian.authorized_publication(epoch, (INSPECT,)):
                check()
                _check_directory(root, directory, store, scope.uuid, scope.mountpoint)
                if _bundle_identity(directory, version_id) != identity:
                    raise PermissionError("Derivative changed before observation")
            return result


def guarded_recover_pending(guardian, scope, *, cancelled):
    """Passive bounded discovery of orphan stage names; never promote or delete."""
    if type(scope) is not Scope:
        raise ValueError("Expected trusted media configuration")
    scope.__post_init__()
    epoch = _authorize(guardian, (RECOVER,))
    deadline = monotonic() + 30
    def check():
        _check(guardian, epoch, cancelled, deadline)
    check()
    store = _parts(scope.store_root)
    with pin_volume(scope.uuid, scope.mountpoint) as root, _walk(root, store) as directory:
        with worker_lease(directory):
            _check_directory(root, directory, store, scope.uuid, scope.mountpoint)
            names = []
            complete = True
            with os.scandir(directory) as entries:
                for index, entry in enumerate(entries):
                    check()
                    if index >= _MAX_INVENTORY:
                        complete = False
                        break
                    if _PENDING.fullmatch(entry.name):
                        names.append(entry.name)
            with guardian.authorized_publication(epoch, (RECOVER,)):
                check()
                _check_directory(root, directory, store, scope.uuid, scope.mountpoint)
            return Pending(tuple(sorted(names)), complete)
