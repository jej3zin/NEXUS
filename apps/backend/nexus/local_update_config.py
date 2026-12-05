"""Snapshot explicitly selected configuration files, never an entire home directory.

Roots must be trusted, private directories. Quiesce configuration writers first.
Recovery produces a new directory; the running installation is never overwritten.
"""
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat

MAX_FILE = 16 * 1024**2
MAX_TOTAL = 64 * 1024**2
MAX_FILES = 256
MANIFEST = 'manifest.json'


def _name(value: str) -> str:
    if not isinstance(value, str) or not value or '\\' in value or '\x00' in value:
        raise ValueError('Invalid configuration path')
    parts = value.split('/')
    if any(part in {'', '.', '..'} for part in parts) or PurePosixPath(value).is_absolute():
        raise ValueError('Invalid configuration path')
    return value


def _root(path: Path) -> Path:
    if path.is_symlink() or not path.is_dir():
        raise ValueError('Trusted directory required')
    return path.resolve(strict=True)


def _read(root: Path, name: str, maximum: int) -> bytes:
    # Open relative to directory descriptors; never follow candidate symlinks.
    parts = _name(name).split('/')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for part in parts[:-1]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file_fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
                raise ValueError('Configuration file exceeds limits or is not regular')
            data = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
            if len(data) > maximum or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError('Configuration file changed during snapshot')
            return data
    finally:
        os.close(fd)


def _sync_dir(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(root: Path, name: str, data: bytes):
    target = root / _name(name)
    parent = root
    for part in PurePosixPath(name).parts[:-1]:
        parent = parent / part
        parent.mkdir(mode=0o700, exist_ok=True)
        meta = parent.lstat()
        if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
            raise PermissionError('Unsafe recovery directory')
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    parent = target.parent
    while True:
        _sync_dir(parent)
        if parent == root:
            break
        parent = parent.parent


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snapshot_config(source: Path, destination: Path, paths: tuple[str, ...]) -> str:
    source = _root(source)
    names = tuple(_name(name) for name in paths)
    if not 0 <= len(names) <= MAX_FILES or len(set(names)) != len(names):
        raise ValueError('Invalid configuration allowlist')
    destination = _root(destination.parent) / destination.name
    if destination.is_relative_to(source):
        raise ValueError('Backup must be outside the source directory')
    destination.mkdir(mode=0o700)
    try:
        files = []
        total = 0
        for name in sorted(names):
            data = _read(source, name, min(MAX_FILE, MAX_TOTAL - total))
            total += len(data)
            _write(destination, 'files/' + name, data)
            files.append({'path': name, 'size': len(data), 'sha256': _digest(data)})
        manifest = json.dumps({'version': 1, 'files': files}, sort_keys=True, separators=(',', ':')).encode()
        _write(destination, MANIFEST, manifest)
        _sync_dir(destination.parent)
        return _digest(manifest)
    except BaseException:
        shutil.rmtree(destination)
        raise


def recover_config(snapshot: Path, destination: Path, expected_sha256: str) -> None:
    snapshot = _root(snapshot)
    manifest = _read(snapshot, MANIFEST, 1024**2)
    if not hmac.compare_digest(_digest(manifest), expected_sha256):
        raise ValueError('Configuration manifest digest mismatch')
    doc = json.loads(manifest)
    if doc.get('version') != 1 or not isinstance(doc.get('files'), list) or not 0 <= len(doc['files']) <= MAX_FILES:
        raise ValueError('Invalid configuration manifest')
    destination = _root(destination.parent) / destination.name
    if destination.is_relative_to(snapshot):
        raise ValueError('Recovery must be outside the snapshot')
    destination.mkdir(mode=0o700)
    try:
        names = set()
        total = 0
        for entry in doc['files']:
            name = _name(entry['path'])
            size = entry['size']
            if name in names or type(size) is not int or not 0 <= size <= min(MAX_FILE, MAX_TOTAL - total):
                raise ValueError('Invalid configuration manifest entry')
            data = _read(snapshot, 'files/' + name, size)
            if len(data) != size or not hmac.compare_digest(_digest(data), entry['sha256']):
                raise ValueError('Configuration file digest mismatch')
            _write(destination, name, data)
            names.add(name)
            total += size
        _sync_dir(destination.parent)
    except BaseException:
        shutil.rmtree(destination)
        raise
