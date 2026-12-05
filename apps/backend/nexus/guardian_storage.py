"""Explicit provisioning of independent Guardian storage.

Reconciles the storage format from PR #63 with the scoped, shared Guardian
in the consolidated Foundation. Never provision implicitly at backend startup.
The caller must also quiesce older writers that do not honor the current
Foundation directory lease. No user database rollback may restore this store.
"""
from contextlib import closing, contextmanager
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
from time import monotonic

from nexus.guardian import RuntimeGuardian
from nexus.schema_objects import SCHEMA_OBJECTS

DB = "guardian.db"
MARKER = "migration.lock"
TIME_LIMIT = 30


def _private(path, directory=False):
    info = path.lstat()
    check = stat.S_ISDIR if directory else stat.S_ISREG
    if (not check(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or (not directory and info.st_nlink != 1)):
        raise PermissionError("Unsafe Guardian storage")
    return info


def _canonical(path, directory=False):
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Canonical absolute Guardian storage required")
    return _private(path, directory)


@contextmanager
def _directory(path):
    expected = _canonical(path, True)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if ((info.st_dev, info.st_ino) != (expected.st_dev, expected.st_ino)
                or info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise PermissionError("Guardian directory changed")
        yield fd
    finally:
        os.close(fd)


@contextmanager
def _migration_lock(directory, *, create):
    flags = os.O_RDWR | os.O_CREAT if create else os.O_RDONLY
    fd = os.open(MARKER, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=directory)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError("Unsafe Guardian migration marker")
        fcntl.flock(fd, (fcntl.LOCK_EX if create else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        marker = os.read(fd, 2)
        if marker not in (b"", b"1"):
            raise ValueError("Invalid Guardian migration marker")
        yield fd, marker
    finally:
        os.close(fd)


def _connect(path, mode):
    return sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=0.15)


def _state(db):
    rows = db.execute("SELECT id, stopped FROM guardian_state").fetchall()
    if rows not in ([(1, 0)], [(1, 1)]):
        raise ValueError("Invalid Guardian state")
    return rows[0][1]


def _schema(db):
    # Preserve the existing two-table canonical schema. Reject alternate
    # definitions rather than opening an unexpected trigger or view.
    def normalized(value):
        return " ".join(value.split()).replace(" IF NOT EXISTS ", " ", 1)
    for name, statement in zip(("guardian_audit", "guardian_state"), SCHEMA_OBJECTS["guardian"][:2]):
        row = db.execute("SELECT type,sql FROM sqlite_schema WHERE name=?", (name,)).fetchone()
        if row is None or row[0] != "table" or normalized(row[1]) != normalized(statement):
            raise ValueError("Invalid Guardian schema")
    _state(db)


def _validate(path):
    _canonical(path)
    deadline = monotonic() + TIME_LIMIT
    with closing(_connect(path, "ro")) as db:
        db.execute("PRAGMA query_only=ON")
        db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
        _schema(db)
        if db.execute("PRAGMA quick_check(1)").fetchall() != [("ok",)]:
            raise ValueError("Invalid Guardian database")
        # Dedicated storage must not contain copied application tables or triggers.
        objects = db.execute("SELECT name,type FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").fetchall()
        if set(objects) != {("guardian_audit", "table"), ("guardian_state", "table")}:
            raise ValueError("Unexpected shared security database objects")


def open_guardian(security_root, policy):
    """Open an explicitly provisioned store. Never reset, create or migrate it."""
    with _directory(security_root) as directory, _migration_lock(directory, create=False) as (_, marker):
        if marker != b"1":
            raise PermissionError("Guardian migration incomplete")
        path = security_root / DB
        _validate(path)
        return RuntimeGuardian(path, policy, shared_control=True)


def provision_guardian(security_root, legacy, policy, *, confirmed_quiesced=False):
    """Copy only Guardian state/audit into a new, private, independent store.

    Source and destination must be canonical existing locations; destination
    directory must be explicitly created by the operator. Current Foundation
    holds a shared flock on the source directory throughout its lifetime.
    Older controllers need explicit operator quiescence as well.
    """
    if confirmed_quiesced is not True:
        raise PermissionError("Explicit quiescence confirmation required")
    _canonical(legacy)
    _canonical(security_root, True)
    if (security_root.is_relative_to(legacy.parent)
            or legacy.parent.is_relative_to(security_root)):
        raise ValueError("Guardian storage must be independent of rollback data")
    path = security_root / DB
    with _directory(legacy.parent) as source_dir, _directory(security_root) as target_dir:
        fcntl.flock(source_dir, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with _migration_lock(target_dir, create=True) as (lease, marker):
            if marker or os.path.lexists(path):
                raise FileExistsError("Existing or incomplete Guardian migration; review required")
            deadline = monotonic() + TIME_LIMIT
            fd, name = tempfile.mkstemp(prefix=".guardian-", dir=security_root)
            os.close(fd)
            stage = Path(name)
            try:
                with closing(_connect(legacy, "ro")) as src, closing(_connect(stage, "rw")) as dst, dst:
                    src.execute("PRAGMA query_only=ON")
                    src.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
                    src.execute("BEGIN")
                    _schema(src)
                    # Preserve every existing audit row and original ID. Never
                    # silently truncate or carry runtime approvals into a new store.
                    dst.execute("BEGIN IMMEDIATE")
                    for statement in SCHEMA_OBJECTS["guardian"][:2]:
                        dst.execute(statement)
                    dst.execute("INSERT INTO guardian_state VALUES (1,1)")
                    cursor = src.execute("SELECT id,timestamp,action,decision FROM guardian_audit ORDER BY id")
                    count = 0
                    while batch := cursor.fetchmany(256):
                        if monotonic() >= deadline:
                            raise TimeoutError("Guardian migration budget exceeded")
                        dst.executemany("INSERT INTO guardian_audit(id,timestamp,action,decision) VALUES(?,?,?,?)", batch)
                        count += len(batch)
                    if dst.execute("SELECT COUNT(*) FROM guardian_audit").fetchone() != (count,):
                        raise ValueError("Guardian audit migration mismatch")
                    # Even a previously running profile requires a new explicit
                    # resume; a marker-only legacy stop cannot be lost.
                    if not _state(src):
                        RuntimeGuardian._audit(dst, "guardian.stop", "allow")
                _validate(stage)
                with stage.open("rb") as stream:
                    os.fsync(stream.fileno())
                if monotonic() >= deadline:
                    raise TimeoutError("Guardian migration budget exceeded")
                # No replacement. A crash after publication but before the
                # marker is durable requires review, not silent adoption.
                os.link(stage, path)
                stage.unlink()
                os.fsync(target_dir)
                os.lseek(lease, 0, os.SEEK_SET)
                if os.write(lease, b"1") != 1:
                    raise OSError("Guardian migration marker write incomplete")
                os.fsync(lease)
                os.fsync(target_dir)
            finally:
                stage.unlink(missing_ok=True)
    return open_guardian(security_root, policy)
