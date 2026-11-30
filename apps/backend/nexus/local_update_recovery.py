"""Combined database/configuration recovery bundle for a quiesced installation.

All roots are trusted and private. The caller retains the returned digest outside
this bundle and must hold the deployment lock. No live files are replaced.
"""
from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat

from nexus.local_update_backup import snapshot_database
from nexus.local_update_config import recover_config, snapshot_config


def _sync(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _new_root(path: Path) -> Path:
    if path.parent.is_symlink():
        raise ValueError('Trusted parent required')
    path = path.parent.resolve(strict=True) / path.name
    path.mkdir(mode=0o700)
    return path


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_bundle(database: Path, config_root: Path, paths: tuple[str, ...],
                  destination: Path) -> str:
    config_root = config_root.resolve(strict=True)
    if destination.resolve().is_relative_to(config_root):
        raise ValueError('Backup must be outside live configuration')
    root = _new_root(destination)
    try:
        db_sha = snapshot_database(database, root / 'database.sqlite')
        config_sha = snapshot_config(config_root, root / 'config', paths)
        manifest = json.dumps({'version': 1, 'database_sha256': db_sha,
                               'config_sha256': config_sha}, sort_keys=True).encode()
        with (root / 'bundle.json').open('xb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(manifest)
            stream.flush()
            os.fsync(stream.fileno())
        _sync(root)
        _sync(root.parent)
        return _sha(manifest)
    except BaseException:
        shutil.rmtree(root)
        raise


def _verified_database(source: Path, target: Path, expected: str):
    # Hash the bytes actually copied, then check the copied standalone database.
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as src:
        if not stat.S_ISREG(os.fstat(src.fileno()).st_mode):
            raise ValueError('Database snapshot must be a regular file')
        digest = hashlib.sha256()
        with target.open('xb') as dst:
            os.fchmod(dst.fileno(), 0o600)
            while chunk := src.read(1024 * 1024):
                digest.update(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
    if not hmac.compare_digest(digest.hexdigest(), expected):
        raise ValueError('Database digest mismatch')
    with closing(sqlite3.connect(target.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('Database integrity check failed')


def recover_bundle(bundle: Path, destination: Path, expected_sha256: str) -> None:
    if bundle.is_symlink():
        raise ValueError('Trusted bundle required')
    bundle = bundle.resolve(strict=True)
    if destination.resolve().is_relative_to(bundle):
        raise ValueError('Recovery must be outside bundle')
    fd = os.open(bundle / 'bundle.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Invalid bundle manifest')
        manifest = stream.read(4097)
    if len(manifest) > 4096 or not hmac.compare_digest(_sha(manifest), expected_sha256):
        raise ValueError('Bundle manifest digest mismatch')
    doc = json.loads(manifest)
    if doc.get('version') != 1:
        raise ValueError('Invalid bundle version')
    root = _new_root(destination)
    try:
        _verified_database(bundle / 'database.sqlite', root / 'database.sqlite', doc['database_sha256'])
        recover_config(bundle / 'config', root / 'config', doc['config_sha256'])
        _sync(root)
        _sync(root.parent)
    except BaseException:
        shutil.rmtree(root)
        raise
