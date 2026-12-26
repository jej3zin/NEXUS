"""Pure, bounded library-to-knowledge preview. No I/O or authority."""
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
import json
import re

from . import knowledge_stage
from .library_inventory import InventoryEntry
from .library_volumes import _UUID

MAX_BYTES = 1024 * 1024
_HASH = re.compile(r"[0-9a-f]{64}", re.ASCII)
_KINDS = {"txt": ".txt", "jsonl": ".jsonl"}
_FORBIDDEN = {"security", "quarantine", "pending", "incomplete", "derivatives"}


def _digest(value):
    if type(value) is not str or not _HASH.fullmatch(value):
        raise ValueError("Expected exact SHA-256")
    return value


def _parts(value):
    if type(value) is not bytes or not 1 <= len(value) <= 1024:
        raise ValueError("Invalid source path")
    try:
        parts = value.decode("utf-8", errors="strict").split("/")
    except UnicodeError as exc:
        raise ValueError("Unsupported source path encoding") from exc
    if (len(parts) > 32 or any(
        part in ("", ".", "..") or len(part.encode("utf-8")) > 255
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in part)
        or part.casefold() in _FORBIDDEN for part in parts
    )):
        raise ValueError("Unsafe source path")
    return tuple(parts)


@dataclass(frozen=True)
class SourceClaim:
    """Metadata supplied by a controller, not proof of custody or approval."""
    volume_uuid: str = field(repr=False)
    root: bytes = field(repr=False)
    entry: InventoryEntry = field(repr=False)
    kind: str
    sha256: str
    eligibility_evidence_sha256: str

    def __post_init__(self):
        if type(self.volume_uuid) is not str or not _UUID.fullmatch(self.volume_uuid):
            raise ValueError("Invalid volume UUID")
        if type(self.entry) is not InventoryEntry:
            raise ValueError("Expected inventory observation")
        root, path = _parts(self.root), _parts(self.entry.path)
        if (len(root) < 2 or root[0] != "Library" or
                len(path) <= len(root) or path[:len(root)] != root):
            raise PermissionError("Source outside explicit Library root")
        if (type(self.kind) is not str or self.kind not in _KINDS
                or not path[-1].lower().endswith(_KINDS[self.kind])):
            raise ValueError("Unsupported preview kind or extension")
        e = self.entry
        if (any(type(n) is not int or not 0 <= n <= 2**63-1
                for n in (e.size, e.inode, e.mtime_ns, e.ctime_ns))
                or not 1 <= e.size <= MAX_BYTES or e.inode == 0):
            raise ValueError("Invalid bounded observation")
        _digest(self.sha256)
        _digest(self.eligibility_evidence_sha256)


@dataclass(frozen=True)
class Preview:
    identity: str
    source_sha256: str
    batch_sha256: str
    record_sha256: tuple[str, ...]
    review_required: bool = field(default=True, init=False)
    production_qualified: bool = field(default=False, init=False)


def preview(claim: SourceClaim, data: bytes, *, cancelled) -> Preview:
    """Accept exact bytes only. Does not read, stage, approve or classify.

    Source claims (including eligibility digest) are not authorization.
    A future guarded reader must independently pin volume and observation,
    validate eligibility, and bind approval to this exact identity.
    """
    if cancelled():
        raise InterruptedError("Knowledge preview cancelled")
    if type(claim) is not SourceClaim:
        raise ValueError("Expected source claim")
    if type(data) is not bytes or len(data) != claim.entry.size:
        raise ValueError("Source size mismatch")
    digest = sha256(data).hexdigest()
    if not compare_digest(digest, claim.sha256):
        raise ValueError("Source digest mismatch")
    meta, records = knowledge_stage.manifest(claim.kind, data)
    if cancelled():
        raise InterruptedError("Knowledge preview cancelled")
    e = claim.entry
    ordered = tuple(record.digest for record in records)
    payload = {
        "schema": "library-knowledge-preview-v1",
        "volume_uuid": claim.volume_uuid,
        "root_hex": claim.root.hex(),
        "path_hex": e.path.hex(),
        "size": e.size,
        "inode": e.inode,
        "mtime_ns": e.mtime_ns,
        "ctime_ns": e.ctime_ns,
        "kind": claim.kind,
        "source_sha256": digest,
        "eligibility_evidence_sha256": claim.eligibility_evidence_sha256,
        "batch_sha256": meta["digest"],
        "record_sha256": ordered,
    }
    identity = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=True).encode("ascii")).hexdigest()
    return Preview(identity, digest, meta["digest"], ordered)
