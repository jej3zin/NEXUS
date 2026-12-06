"""Prepare independent release data while all application writers are stopped.

The caller holds install.lock and has quiesced all writers. Never copy the
independent Guardian, credentials from arbitrary locations or unknown files.
"""
from contextlib import closing, contextmanager
import fcntl
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile
import uuid

from nexus.local_update_policy import Candidate
from nexus.local_update_recovery import create_bundle, recover_bundle
from nexus.local_update_release import selected

DATABASE = "nexus/foundation/nexus.db"
TRANSIENT = frozenset({
    DATABASE, DATABASE + "-wal", DATABASE + "-shm",
    "nexus/foundation/api-token",
    "nexus/foundation/.backend.lock",
    "nexus/foundation/.operational-history.lock",
})
MAX_STATE_FILES = 256


def private(path, directory=False):
    meta = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077
            or (not directory and meta.st_nlink != 1)):
        raise PermissionError("Unsafe managed state")
    return path


def _sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def state_root(root, sha):
    import re
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid state release identity")
    return private(private(root / "state", True) / sha, True)


def inventory(root):
    """Reject unexpected state before preparing any activation."""
    root = private(root, True)
    files, directories = set(), set()
    def fail(error):
        raise error
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        for name in dirs + names:
            path = Path(directory) / name
            relative = path.relative_to(root).as_posix()
            if len(files) + len(directories) >= MAX_STATE_FILES:
                raise ValueError("Managed state exceeds inventory limit")
            if (relative == "security" or relative.startswith("security/")
                    or relative == "nexus/security" or relative.startswith("nexus/security/")
                    or name in {"guardian.db", "migration.lock"}
                    or name.endswith((".guardian-stop", ".guardian-control"))):
                raise PermissionError("Security state must remain outside release data")
            if name in dirs:
                private(path, True)
                directories.add(relative)
            else:
                private(path)
                files.add(relative)
    if DATABASE not in files:
        raise FileNotFoundError("Managed database missing")
    return files - TRANSIENT, directories


@contextmanager
def quiesced_source(source):
    """Hold the canonical Foundation directory lease across snapshot/publication.

    Older writers that ignore this lease still require explicit quiescence.
    Never create, rotate or remove the source credential or its lock files.
    """
    foundation = source / "nexus/foundation"
    for path in (source, source / "nexus", foundation):
        private(path, True)
        if path.resolve(strict=True) != path:
            raise PermissionError("Noncanonical Foundation source")
    expected = foundation.lstat()
    fd = os.open(foundation, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        actual = os.fstat(fd)
        if ((actual.st_dev, actual.st_ino) != (expected.st_dev, expected.st_ino)
                or actual.st_uid != os.getuid() or actual.st_mode & 0o077):
            raise PermissionError("Foundation source changed")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Foundation source has an active writer or credential lease") from exc
        yield
    finally:
        os.close(fd)


def prepare_state(root, candidate: Candidate, *, config_paths: tuple[str, ...]):
    """Snapshot and recover into a NEW state directory. Never overwrite."""
    root = private(Path(root).absolute(), True)
    if root.name != "managed" or root.resolve() != root or selected(root) != candidate.base_sha:
        raise ValueError("Current release changed or unsafe root")
    source = state_root(root, candidate.base_sha)
    with quiesced_source(source):
        return _prepare_from(root, source, candidate.head_sha, config_paths,
                             candidate.base_sha, lambda: selected(root) == candidate.base_sha)


def bootstrap_state(root, source, sha, *, config_paths: tuple[str, ...]):
    """Import a separately reviewed, quiesced XDG state; never select a release."""
    import re
    root = private(Path(root).absolute(), True)
    source = private(Path(source).absolute(), True)
    if (root.name != "managed" or root.resolve() != root or source.resolve() != source
            or source.is_relative_to(root) or root.is_relative_to(source)
            or not re.fullmatch(r"[0-9a-f]{40}", sha)):
        raise ValueError("Independent canonical bootstrap source required")
    if os.path.lexists(root / "current") or os.path.lexists(root / "pending-install.json"):
        raise FileExistsError("Managed installation already initialized")
    parent = root / "state"
    parent.mkdir(mode=0o700, exist_ok=True)
    private(parent, True)
    with quiesced_source(source):
        return _prepare_from(root, source, sha, config_paths, "bootstrap",
                             lambda: not os.path.lexists(root / "current")
                             and not os.path.lexists(root / "pending-install.json"))


def _prepare_from(root, source, target_sha, config_paths, base_sha, unchanged):
    files, directories = inventory(source)
    if len(set(config_paths)) != len(config_paths) or set(config_paths) != files:
        raise ValueError("Every non-transient state file requires explicit review")
    parent = private(root / "state", True)
    target = parent / target_sha
    if os.path.lexists(target):
        raise FileExistsError("Candidate state already exists")
    backups = root / "backups"
    backups.mkdir(mode=0o700, exist_ok=True)
    private(backups, True)
    name = base_sha + "-" + target_sha + "-" + uuid.uuid4().hex
    backup = backups / name
    digest = create_bundle(source / DATABASE, source, config_paths, backup)
    receipt = backups / (name + ".json")
    with receipt.open("x") as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump({"base_sha": base_sha, "head_sha": target_sha,
                   "bundle_sha256": digest, "config_paths": sorted(config_paths),
                   "directories": sorted(directories)}, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    _sync(backups)
    with tempfile.TemporaryDirectory(prefix=".prepare-", dir=parent) as directory:
        stage = Path(directory)
        recovered = stage / "recovered"
        recover_bundle(backup, recovered, digest)
        ready = stage / "state"
        os.rename(recovered / "config", ready)
        for relative in sorted(directories):
            (ready / relative).mkdir(mode=0o700, parents=True, exist_ok=True)
        db = ready / DATABASE
        db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.rename(recovered / "database.sqlite", db)
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
            if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Recovered database is not healthy")
        if inventory(ready) != (files, directories):
            raise ValueError("Recovered state inventory mismatch")
        for directory, _, _ in os.walk(ready, topdown=False):
            _sync(Path(directory))
        if not unchanged() or os.path.lexists(target):
            raise RuntimeError("State publication conflict")
        os.rename(ready, target)
        _sync(parent)
    return {"backup": name, "bundle_sha256": digest, "state": target}
