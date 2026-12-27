"""Internal Guardian-gated exact source preview, never knowledge publication."""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path
from time import monotonic

from .guardian import Decision
from .library_catalog_guardian import _authorize, _cancelled
from .library_inventory import _mount_id
from .library_knowledge_preview import SourceClaim, _parts, preview
from .library_media_store import _source, _source_matches, _read
from .library_volume_handle import pin_volume, mount_id_matches
from .library_volumes import _UUID, inspect_volume

READ = "library.knowledge.source.read"
PREVIEW = "library.knowledge.preview"
ELIGIBILITY = "library.knowledge.source.eligibility.approve"
_ACTIONS = (READ, PREVIEW)
TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Scope:
    """Trusted operator configuration, not supplied by a model or endpoint."""
    uuid: str = field(repr=False)
    mountpoint: str = field(repr=False)
    source_root: bytes = field(repr=False)

    def __post_init__(self):
        if type(self.uuid) is not str or not _UUID.fullmatch(self.uuid):
            raise ValueError("Invalid library volume UUID")
        path = self.mountpoint
        if (type(path) is not str or not 1 <= len(path) <= 4096
                or not path.startswith("/") or path.startswith("//")
                or path == "/" or str(Path(path)) != path
                or ".." in Path(path).parts
                or any(ord(c) < 32 or ord(c) == 127 for c in path)):
            raise ValueError("Invalid library mountpoint")
        parts = _parts(self.source_root)
        if len(parts) < 2 or parts[0] != "Library":
            raise ValueError("Expected explicit library source root")

    def approval_scope(self, claim):
        self.__post_init__()
        if type(claim) is not SourceClaim:
            raise ValueError("Expected exact source claim")
        claim.__post_init__()
        if (claim.volume_uuid, claim.root) != (self.uuid, self.source_root):
            raise PermissionError("Claim outside trusted source scope")
        e = claim.entry
        fields = [self.uuid, self.mountpoint, self.source_root.hex(),
                  e.path.hex(), e.size, e.inode, e.mtime_ns, e.ctime_ns,
                  claim.kind, claim.sha256, claim.eligibility_evidence_sha256,
                  "library-knowledge-preview-v1"]
        digest = sha256(json.dumps(fields, separators=(",", ":"),
                                   ensure_ascii=True).encode("ascii")).hexdigest()
        return "library.knowledge.preview.v1:" + digest


def _volume_identity(fd):
    info = os.fstat(fd)
    return info.st_dev, info.st_ino, _mount_id(fd)


def _read_exact(fd, root, claim, check):
    data = _read(fd, claim.entry.size, check)
    if (len(data) != claim.entry.size or sha256(data).hexdigest() != claim.sha256
            or not _source_matches(os.fstat(fd), root, claim.entry)):
        raise PermissionError("Knowledge source digest or observation changed")
    return data


def guarded_preview(guardian, scope, claim, *, approval, cancelled):
    """Return only the digest preview, never source bytes."""
    result, _ = _observe(guardian, scope, claim, approval=approval, cancelled=cancelled)
    return result


def _observe(guardian, scope, claim, *, approval, cancelled, observation=None):
    """Internal trusted observation after one-use approval.

    Caller must establish eligibility independently; approval binds an exact
    evidence reference but does not attest malware absence, rights or truth.
    Original is opened read-only through a pinned regular single-link inode.
    No DB writes (other than Guardian audit), staging, or approval of knowledge.
    """
    if type(scope) is not Scope:
        raise ValueError("Expected trusted source scope")
    approval_scope = scope.approval_scope(claim)
    if type(approval) is not str or not 1 <= len(approval) <= 256:
        raise PermissionError("Independent source eligibility approval required")
    deadline = monotonic() + TIMEOUT_SECONDS
    if cancelled():
        raise InterruptedError("Knowledge read cancelled")
    with guardian.lock:
        epoch = _authorize(guardian, _ACTIONS)
        if guardian.policy.evaluate(ELIGIBILITY) != Decision.APPROVAL_REQUIRED:
            raise PermissionError("Explicit eligibility approval policy required")
        guardian.require(ELIGIBILITY, scope=approval_scope, approval=approval)
        if guardian.epoch != epoch:
            raise PermissionError("Knowledge read revoked")

    def stop():
        return _cancelled(guardian, epoch, cancelled) or monotonic() >= deadline

    def check():
        if stop():
            raise InterruptedError("Knowledge read interrupted or revoked")

    parts = _parts(claim.entry.path)
    check()
    with pin_volume(scope.uuid, scope.mountpoint) as root:
        identity = _volume_identity(root)
        with _source(root, parts, claim.entry) as (fd, ancestors):
            data = _read_exact(fd, root, claim, check)
            result = preview(claim, data, cancelled=stop)
            # Check bytes again after the bounded parser; no lock held across
            # parsing or either content read.
            _read_exact(fd, root, claim, check)
            check()
            # Re-pin the currently visible UUID mount before final observation.
            with pin_volume(scope.uuid, scope.mountpoint) as visible:
                if _volume_identity(visible) != identity:
                    raise PermissionError("Knowledge volume changed")
                with guardian.authorized_publication(epoch, _ACTIONS):
                    check()
                    if guardian.policy.evaluate(ELIGIBILITY) != Decision.APPROVAL_REQUIRED:
                        raise PermissionError("Eligibility policy changed")
                    if (not mount_id_matches(root, Path(scope.mountpoint))
                            or inspect_volume(scope.uuid, scope.mountpoint)["status"] != "available"):
                        raise PermissionError("Knowledge volume unavailable")
                    # Rewalk from the visible root, rejecting swapped ancestor
                    # directories and paths even when the pinned inode survives.
                    with _source(visible, parts, claim.entry) as (_, current):
                        if (current != ancestors
                                or not _source_matches(os.fstat(fd), root, claim.entry)):
                            raise PermissionError("Knowledge source path changed")
                    check()
                    if observation is not None:
                        observation.append((identity, ancestors))
                    return result, data


def _recheck_observation(scope, claim, observed, check):
    """Rewalk an already authorized observation without reading source bytes.

    Trusted caller checks its existing lease, policy and Guardian epoch. This
    checks visible volume, ancestor identities and exact file stat, not a
    filesystem transaction or protection against privileged external writers.
    """
    check()
    scope.approval_scope(claim)
    identity, ancestors = observed
    with pin_volume(scope.uuid, scope.mountpoint) as root:
        if (_volume_identity(root) != identity
                or not mount_id_matches(root, Path(scope.mountpoint))
                or inspect_volume(scope.uuid, scope.mountpoint)["status"] != "available"):
            raise PermissionError("Knowledge source volume changed after observation")
        with _source(root, _parts(claim.entry.path), claim.entry) as (_, current):
            if current != ancestors:
                raise PermissionError("Knowledge source ancestors changed after observation")
            check()
