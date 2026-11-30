"""Stable, private Guardian database; never include it in a release rollback.

Legacy migration requires the old backend to be stopped. The security database
is authoritative after migration; never roll back to code that uses nexus.db
for Guardian state.
"""
from contextlib import closing
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
import tempfile

from nexus.guardian import RuntimeGuardian, Policy


def _private(path: Path, directory: bool = False):
    meta = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError('Unsafe Guardian storage')


def _connect(path: Path, mode: str):
    return sqlite3.connect(path.absolute().as_uri() + '?mode=' + mode, uri=True, timeout=5)


def _state(db):
    rows = db.execute('SELECT id, stopped FROM guardian_state').fetchall()
    if rows not in ([(1, 0)], [(1, 1)]):
        raise ValueError('Invalid Guardian state')
    return rows[0][1]


def _validate(path: Path):
    _private(path)
    with closing(_connect(path, 'ro')) as db:
        _state(db)
        db.execute('SELECT id,timestamp,action,decision FROM guardian_audit LIMIT 1').fetchall()
        if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise ValueError('Invalid Guardian database')


def _initialize(path: Path, legacy: Path, fresh: bool):
    _private(legacy)
    with closing(_connect(legacy, 'ro')) as src, closing(_connect(path, 'rw')) as dst, dst:
        src.execute('BEGIN')
        names = {row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('guardian_state','guardian_audit')")}
        if names and names != {'guardian_state', 'guardian_audit'}:
            raise ValueError('Incomplete legacy Guardian schema')
        dst.execute('BEGIN IMMEDIATE')
        dst.execute('CREATE TABLE guardian_state (id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL)')
        dst.execute('CREATE TABLE guardian_audit (id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL)')
        if names:
            stopped = _state(src)
            dst.executemany('INSERT INTO guardian_audit(id,timestamp,action,decision) VALUES (?,?,?,?)',
                            src.execute('SELECT id,timestamp,action,decision FROM guardian_audit ORDER BY id'))
        else:
            # Existing databases with no Guardian record require explicit resume.
            stopped = int(not fresh)
            if stopped:
                RuntimeGuardian._audit(dst, 'guardian.stop', 'allow')
        # Schema migrations can create Guardian tables in restored data.
        # Existing data without independent security state cannot prove that
        # current permission to run was granted. Preserve historical audits.
        if not stopped and (not fresh or os.path.lexists(legacy.with_name(legacy.name + '.guardian-stop'))):
            stopped = 1
            RuntimeGuardian._audit(dst, 'guardian.stop', 'allow')
        dst.execute('INSERT INTO guardian_state VALUES (1,?)', (stopped,))


def _sync(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def open_guardian(security_root: Path, legacy: Path, policy: Policy, *, fresh: bool = False):
    if security_root.resolve().is_relative_to(legacy.parent.resolve()):
        raise ValueError('Guardian storage must be outside the rollback data directory')
    security_root.mkdir(mode=0o700, exist_ok=True)
    _private(security_root, True)
    path = security_root / 'guardian.db'
    lock = security_root / 'migration.lock'
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        _private(lock)
        fcntl.flock(fd, fcntl.LOCK_EX)
        initialized = os.read(fd, 2)
        if initialized not in (b'', b'1'):
            raise ValueError('Invalid Guardian migration marker')
        if path.exists() or path.is_symlink():
            _validate(path)
        else:
            if initialized:
                raise RuntimeError('Guardian database missing; refusing to reset security state')
            temp_fd, name = tempfile.mkstemp(prefix='.guardian-', dir=security_root)
            os.close(temp_fd)
            temporary = Path(name)
            try:
                _initialize(temporary, legacy, fresh)
                _validate(temporary)
                with temporary.open('rb') as stream:
                    os.fsync(stream.fileno())
                os.link(temporary, path)
                _sync(security_root)
            finally:
                temporary.unlink(missing_ok=True)
        if not initialized:
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, b'1')
            os.fsync(fd)
            _sync(security_root)
            _sync(security_root.parent)
        return RuntimeGuardian(path, policy)
    finally:
        os.close(fd)
