"""Exact read-only R3c artifact gate; no execution or production authority."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass, field
import os
from pathlib import Path

from . import library_media_translation_artifacts as art

MODEL = "nomic-embed-text:latest"
DIGEST = "0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f"
TAG = "manifests-v2/ollama.com/library/nomic-embed-text/latest"
MANIFEST_BYTES = 708
LAYERS = (
    (art.CONFIG, "31df23ea7daa448f9ccdbbcecce6c14689c8552222b80defd3830707c0139d4f", 420),
    (art.MODEL, "970aa74c0a90ef7482477cf803618e776e173c007bf957f635f1015bfcfef0e6", 274290656),
    ("application/vnd.ollama.image.license", "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4", 11357),
    ("application/vnd.ollama.image.params", "ce4a164fc04605703b485251fe9f1a181688ba0eb6badb80cc6335c0de17ca0d", 17),
)
ENGINE = Path("/usr/bin/ollama")
ENGINE_SHA256 = "92e85c8012ef899c95982303044976c131c238a85374e587c1b75dd4008b5af3"
ENGINE_MAX = 512 * 1024**2


@dataclass(frozen=True)
class Bundle:
    engine: art.Artifact = field(repr=False)
    artifacts: tuple[art.Artifact, ...] = field(repr=False)
    production_qualified: bool = field(default=False, init=False)


def _require(ok, label):
    if not ok:
        raise ValueError(label)


def _directory(path):
    path = Path(path)
    _require(path.is_absolute() and path != Path("/") and path.resolve(strict=True) == path,
             "Explicit canonical artifact directory required")
    return path


def _pin(root, relative, digest, size, stack):
    fd = art._open(root, relative, stack)
    before = art.stamp(fd)
    _require(before[2] == size and art.hash_fd(fd, size) == digest
             and art.stamp(fd) == before, "Exact artifact mismatch")
    return art.Artifact(relative, fd, before, digest)


def _recheck_path(root, item, stack):
    current = art._open(root, item.relative, stack)
    _require(art.stamp(current) == item.identity, "Artifact path identity changed")


@contextmanager
def pinned_bundle(models_dir):
    """Hold exact FD snapshots and rehash on exit, including failed consumers.

    No test/profile selection from callers; only the reviewed Nomic manifest and
    previously observed Ollama engine digest. No executable or shared library
    loading here. FD identity is not an immutable copy or runtime attestation.
    """
    root = _directory(models_dir)
    engine_parent = _directory(ENGINE.parent)
    with ExitStack() as stack:
        def open_dir(path):
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            stack.callback(os.close, fd)
            return fd
        root_fd, engine_root = open_dir(root), open_dir(engine_parent)
        tag_parent, tag_name = art._parent(root_fd, TAG, stack)
        tag_identity = art._tag_identity(tag_parent, tag_name, DIGEST)
        manifest = _pin(root_fd, art.manifest_relative(DIGEST), DIGEST, MANIFEST_BYTES, stack)
        raw = os.pread(manifest.fd, MANIFEST_BYTES, 0)
        _require(art.descriptors(raw, expected_digest=DIGEST) == LAYERS
                 and art.stamp(manifest.fd) == manifest.identity, "Unexpected exact manifest descriptors")
        items = [manifest]
        for kind, digest, size in LAYERS:
            item = _pin(root_fd, art.manifest_relative(digest), digest, size, stack)
            if kind == art.MODEL:
                _require(os.pread(item.fd, 4, 0) == b"GGUF", "Expected GGUF model")
            items.append(item)
        fd = art._open(engine_root, ENGINE.name, stack)
        identity = art.stamp(fd)
        _require(0 < identity[2] <= ENGINE_MAX and os.pread(fd, 4, 0) == b"\x7fELF"
                 and os.fstat(fd).st_mode & 0o111, "Unexpected engine format or size")
        _require(art.hash_fd(fd, identity[2]) == ENGINE_SHA256
                 and art.stamp(fd) == identity, "Exact Ollama engine mismatch")
        engine = art.Artifact(ENGINE.name, fd, identity, ENGINE_SHA256)

        def verify(*, rehash):
            with ExitStack() as check:
                # Reopen absolute roots, all fixed descendants and tag before
                # handing off or reporting success. Never follow the tag.
                for item in (*items, engine):
                    item.verify(rehash=rehash)
                for path, old in ((root, root_fd), (engine_parent, engine_root)):
                    current = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
                    check.callback(os.close, current)
                    a, b = os.fstat(old), os.fstat(current)
                    _require((a.st_dev, a.st_ino) == (b.st_dev, b.st_ino), "Artifact root changed")
                for item in items:
                    item.verify(rehash=False)
                    _recheck_path(root_fd, item, check)
                engine.verify(rehash=False)
                _recheck_path(engine_root, engine, check)
                parent, name = art._parent(root_fd, TAG, check)
                _require(art._tag_identity(parent, name, DIGEST) == tag_identity, "Exact tag changed")

        verify(rehash=False)
        try:
            yield Bundle(engine, tuple(items))
        finally:
            verify(rehash=True)
