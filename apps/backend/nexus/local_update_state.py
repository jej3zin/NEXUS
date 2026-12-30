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

from nexus.local_update_config import MAX_FILE, MAX_FILES, MAX_TOTAL, _name
from nexus.local_update_policy import Candidate
from nexus.local_update_recovery import create_bundle, recover_bundle
from nexus.local_update_release import selected

DATABASE = "nexus/foundation/nexus.db"
PROJECT_LEASE = DATABASE + ".project-activity"
TRANSIENT = frozenset({
    # SQLite owns all database sidecars, including PERSIST rollback journals.
    # The online backup captures database state; never restore a raw journal.
    DATABASE, DATABASE + "-wal", DATABASE + "-shm", DATABASE + "-journal", PROJECT_LEASE,
    "nexus/foundation/api-token",
    "nexus/foundation/.backend.lock",
    "nexus/foundation/.operational-history.lock",
    "nexus/foundation/.developer-startup.lock",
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


def inventory(root, *, prepared=None):
    """Check the complete state and optionally a not-yet-published subtree.

    The caller must serialize writers. The prospective subtree is validated
    under its final relative name, not copied or silently omitted.
    """
    root = private(root, True)
    if root.resolve(strict=True) != root:
        raise PermissionError("Noncanonical managed state")
    files, directories = set(), set()
    config = []
    total = 0

    def add(path, relative, directory):
        nonlocal total
        _name(relative)
        if relative in files or relative in directories:
            raise ValueError("Duplicate managed state path")
        if len(files) + len(directories) >= MAX_STATE_FILES:
            raise ValueError("Managed state exceeds inventory limit")
        name = path.name
        if (relative == "security" or relative.startswith("security/")
                or relative == "nexus/security" or relative.startswith("nexus/security/")
                or name in {"guardian.db", "migration.lock"}
                or name.endswith((".guardian-stop", ".guardian-control"))):
            raise PermissionError("Security state must remain outside release data")
        private(path, directory)
        if directory:
            directories.add(relative)
        else:
            files.add(relative)
            if relative not in TRANSIENT:
                size = path.lstat().st_size
                total += size
                if size > MAX_FILE or total > MAX_TOTAL or len(config) >= MAX_FILES:
                    raise ValueError("Managed state exceeds backup capacity")
                config.append({"path": relative, "size": size, "sha256": "0" * 64})

    def fail(error):
        raise error

    def walk(source, prefix):
        for directory, dirs, names in os.walk(source, followlinks=False, onerror=fail):
            for name in dirs + names:
                path = Path(directory) / name
                relative = path.relative_to(source).as_posix()
                add(path, prefix + relative, name in dirs)

    walk(root, "")
    if DATABASE not in files:
        raise FileNotFoundError("Managed database missing")
    if prepared is not None:
        stage, destination = prepared
        stage = Path(stage)
        _name(destination)
        if (not stage.is_absolute() or stage.resolve(strict=True) != stage
                or stage.is_relative_to(root) or root.is_relative_to(stage)
                or os.path.lexists(root / destination)
                or Path(destination).parent.as_posix() not in directories):
            raise ValueError("Unsafe prospective managed state")
        add(stage, destination, True)
        walk(stage, destination + "/")
    # recover_config reads at most one MiB of manifest. Match its encoding.
    manifest = json.dumps({"version": 1, "files": config}, sort_keys=True,
                          separators=(",", ":")).encode()
    if len(manifest) > 1024**2:
        raise ValueError("Managed state exceeds backup manifest capacity")
    return files - TRANSIENT, directories


@contextmanager
def existing_project_lease(source):
    """Hold an existing project execution lease without creating source files.

    The enclosing Foundation directory lease excludes cooperating backend
    writers. Standalone legacy writers still require explicit quiescence.
    """
    path = source / PROJECT_LEASE
    try:
        fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        yield
        return
    except OSError as exc:
        raise PermissionError("Unsafe project activity lease") from exc
    try:
        info = os.fstat(fd)
        expected = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1
                or (info.st_dev, info.st_ino) != (expected.st_dev, expected.st_ino)):
            raise PermissionError("Unsafe project activity lease")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Foundation source has an active project execution") from exc
        yield
    finally:
        os.close(fd)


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
        with existing_project_lease(source):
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


def _publish_backup_receipt(receipt, document):
    # Stage privately on the same filesystem. A failed write or abrupt exit
    # must never expose an incomplete receipt under its final name.
    with tempfile.TemporaryDirectory(prefix=".receipt-", dir=receipt.parent) as directory:
        staged = Path(directory) / "receipt.json"
        with staged.open("x") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(document, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        # Publish without replacing any prior receipt. Keep the complete bundle
        # for review if receipt publication or synchronization fails.
        os.link(staged, receipt)
    _sync(receipt.parent)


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
    _publish_backup_receipt(receipt, {
        "base_sha": base_sha, "head_sha": target_sha,
        "bundle_sha256": digest, "config_paths": sorted(config_paths),
        "directories": sorted(directories),
    })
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
