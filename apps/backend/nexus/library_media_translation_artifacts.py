"""Read-only exact Ollama model bundle for the observed synthetic profile."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

from .library_media_translation import _unique

LEGACY_MANIFEST = "manifests/registry.ollama.ai/library/qwen3/4b-instruct"
TAG = "manifests-v2/ollama.com/library/qwen3/4b-instruct"
TAG_PREFIX = "../../../../blobs/sha256-"
MODEL_BLOB_DIGEST = "85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9"
DIGEST = "0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0"
MAX_TOTAL = 3 * 1024**3
MAX_METADATA = 64 * 1024
MAX_LAYERS = 12
CONFIG = "application/vnd.docker.container.image.v1+json"
MODEL = "application/vnd.ollama.image.model"
TYPES = {MODEL, *("application/vnd.ollama.image." + name
                  for name in ("template", "system", "params", "license", "messages"))}
_HASH = re.compile(r"sha256:[a-f0-9]{64}", re.ASCII)


def _require(cond, message):
    if not cond:
        raise ValueError(message)


def descriptors(raw, *, expected_digest=DIGEST):
    """Only exact manifest and a bounded text-model layer set."""
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_METADATA
             and sha256(raw).hexdigest() == expected_digest, "Manifest identity mismatch")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed model manifest") from exc
    required = {"schemaVersion", "mediaType", "config", "layers"}
    _require(type(obj) is dict and required <= obj.keys()
             and not (obj.keys() - required - {"runner", "format"})
             and obj.get("runner", "ggml") in ("ggml", "llamacpp")
             and obj.get("format", "gguf") == "gguf"
             and type(obj["schemaVersion"]) is int and obj["schemaVersion"] == 2
             and obj["mediaType"] == "application/vnd.docker.distribution.manifest.v2+json"
             and type(obj["layers"]) is list and 1 <= len(obj["layers"]) <= MAX_LAYERS,
             "Unsupported model manifest")
    result = []
    for index, entry in enumerate([obj["config"], *obj["layers"]]):
        _require(type(entry) is dict and set(entry) == {"mediaType", "digest", "size"},
                 "Unsupported model layer")
        kind, digest, size = entry["mediaType"], entry["digest"], entry["size"]
        _require(type(kind) is str and (kind == CONFIG if index == 0 else kind in TYPES)
                 and type(digest) is str and _HASH.fullmatch(digest) is not None
                 and type(size) is int and 0 < size <= (MAX_TOTAL if kind == MODEL else MAX_METADATA),
                 "Unexpected layer type, identity or size")
        result.append((kind, digest[7:], size))
    _require(sum(kind == MODEL for kind, _, _ in result) == 1
             and len({digest for _, digest, _ in result}) == len(result)
             and sum(size for _, _, size in result) <= MAX_TOTAL,
             "Ambiguous or oversized model bundle")
    if expected_digest == DIGEST:
        _require(any(kind == MODEL and digest == MODEL_BLOB_DIGEST for kind, digest, _ in result),
                 "Model blob differs from observed Ollama profile")
    return tuple(result)


def manifest_relative(digest=DIGEST):
    _require(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}", digest) is not None,
             "Invalid manifest digest")
    return "blobs/sha256-" + digest


def tag_target(digest=DIGEST):
    manifest_relative(digest)
    return TAG_PREFIX + digest


def stamp(fd):
    st = os.fstat(fd)
    _require(stat.S_ISREG(st.st_mode), "Artifact is not regular")
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def hash_fd(fd, expected_size):
    before = stamp(fd)
    _require(before[2] == expected_size, "Artifact size mismatch")
    digest = sha256()
    offset = 0
    while offset < expected_size:
        data = os.pread(fd, min(1024*1024, expected_size-offset), offset)
        _require(bool(data), "Artifact truncated")
        digest.update(data)
        offset += len(data)
    _require(stamp(fd) == before, "Artifact changed during hashing")
    return digest.hexdigest()


def _parent(root, relative, stack):
    """Walk fixed directory descendants without following symlinks."""
    parts = relative.split("/")
    parent = root
    for part in parts[:-1]:
        parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=parent)
        stack.callback(os.close, parent)
    return parent, parts[-1]


def _open(root, relative, stack):
    """Open regular artifact without following symlinks or blocking on FIFOs."""
    parent, name = _parent(root, relative, stack)
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                 dir_fd=parent)
    stack.callback(os.close, fd)
    stamp(fd)
    return fd


def _tag_identity(parent, name, expected_digest):
    """Inspect, never follow, the exact expected V2 relative symlink."""
    first = os.stat(name, dir_fd=parent, follow_symlinks=False)
    _require(stat.S_ISLNK(first.st_mode), "Expected V2 named tag symlink")
    _require(os.readlink(name, dir_fd=parent) == tag_target(expected_digest),
             "V2 tag does not reference expected manifest blob")
    second = os.stat(name, dir_fd=parent, follow_symlinks=False)
    def identity(st):
        return st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns
    _require(identity(first) == identity(second), "V2 tag changed during verification")
    return identity(first)


@dataclass(frozen=True)
class Artifact:
    relative: str
    fd: int = field(repr=False)
    identity: tuple = field(repr=False)
    sha256: str

    def verify(self, *, rehash):
        _require(stamp(self.fd) == self.identity, "Artifact metadata changed")
        if rehash:
            _require(hash_fd(self.fd, self.identity[2]) == self.sha256,
                     "Artifact digest changed")


@contextmanager
def pinned_bundle(root: Path, *, expected_digest=DIGEST):
    root = Path(root)
    _require(root.is_absolute() and root != Path("/") and root.resolve(strict=True) == root,
             "Explicit canonical models directory required")
    with ExitStack() as stack:
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, root_fd)
        tag_parent, tag_name = _parent(root_fd, TAG, stack)
        tag_identity = _tag_identity(tag_parent, tag_name, expected_digest)
        relative = manifest_relative(expected_digest)
        fd = _open(root_fd, relative, stack)
        identity = stamp(fd)
        _require(0 < identity[2] <= MAX_METADATA, "Manifest size mismatch")
        raw = os.pread(fd, identity[2], 0)
        layers = descriptors(raw, expected_digest=expected_digest)
        _require(stamp(fd) == identity, "Manifest changed")
        artifacts = [Artifact(relative, fd, identity, expected_digest)]
        for kind, digest, size in layers:
            relative = "blobs/sha256-" + digest
            fd = _open(root_fd, relative, stack)
            identity = stamp(fd)
            _require(hash_fd(fd, size) == digest and stamp(fd) == identity,
                     "Blob identity mismatch")
            if kind == MODEL:
                _require(os.pread(fd, 4, 0) == b"GGUF", "Expected GGUF model")
            artifacts.append(Artifact(relative, fd, identity, digest))
        for artifact in artifacts:
            artifact.verify(rehash=False)
        _require(_tag_identity(tag_parent, tag_name, expected_digest) == tag_identity,
                 "V2 tag changed before execution")
        try:
            yield tuple(artifacts)
        finally:
            for artifact in artifacts:
                artifact.verify(rehash=True)
            with ExitStack() as recheck:
                current_parent, current_name = _parent(root_fd, TAG, recheck)
                _require(_tag_identity(current_parent, current_name, expected_digest) == tag_identity,
                         "V2 tag changed during execution")
