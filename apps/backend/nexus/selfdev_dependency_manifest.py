"""Read-only verification of preprovisioned, independently reviewed dependencies.

The catalog is not a package resolver or proof of runtime provenance. Never
follow dependency symlinks on the host or install/import any package here.
"""
from hashlib import sha256
import os
from pathlib import PurePosixPath
import re
import stat
from time import monotonic

PREFIXES = {'backend': 'apps/backend/.venv', 'frontend': 'apps/desktop/node_modules',
            'desktop': '.cargo-cache'}
LOCKS = {'backend': 'apps/backend/uv.lock', 'frontend': 'apps/desktop/package-lock.json',
         'desktop': 'apps/desktop/src-tauri/Cargo.lock'}
MAX_ENTRIES = 50_000
MAX_BYTES = 2 * 1024**3
MAX_FILE = 256 * 1024**2
MAX_DEPTH = 48


def _parts(name):
    if (not isinstance(name, str) or not 0 < len(name) <= 1024
            or any(ord(c) < 32 or ord(c) == 127 for c in name) or '\\' in name):
        raise ValueError('Invalid dependency path')
    parts = name.split('/')
    if len(parts) > MAX_DEPTH or any(p in ('', '.', '..') for p in parts):
        raise ValueError('Invalid dependency path')
    return parts


def _link(name, target, group):
    if not isinstance(target, str) or not 0 < len(target) <= 1024 or any(ord(c) < 32 or ord(c) == 127 for c in target):
        raise ValueError('Invalid dependency link')
    if group == 'backend' and re.fullmatch(r'/usr/bin/python(?:3(?:\.\d+)?)?', target):
        return
    if target.startswith('/') or '\\' in target:
        raise ValueError('Absolute dependency link not approved')
    parts = _parts(name)[:-1]
    for part in target.split('/'):
        if part in ('', '.'):
            continue
        if part == '..':
            if not parts:
                raise ValueError('Dependency link escapes its tree')
            parts.pop()
        else:
            parts.append(part)


def parse_catalog(value, manifest):
    """Bind three independently approved inventories to the exact source locks."""
    if not isinstance(value, dict) or set(value) != set(PREFIXES):
        raise ValueError('Three dependency catalogs required')
    catalogs = {}
    for group, item in value.items():
        if not isinstance(item, dict) or set(item) != {'lock_sha256', 'entries'}:
            raise ValueError('Invalid dependency catalog')
        digest, entries = item['lock_sha256'], item['entries']
        if (not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                or manifest.get(LOCKS[group]) != digest):
            raise ValueError('Dependency catalog does not match source lock')
        if not isinstance(entries, dict) or not 1 <= len(entries) <= MAX_ENTRIES:
            raise ValueError('Bounded dependency inventory required')
        for name, spec in entries.items():
            parts = _parts(name)
            if not isinstance(spec, str):
                raise ValueError('Invalid dependency entry')
            if spec.startswith('l:'):
                _link(name, spec[2:], group)
            elif spec != 'd' and not re.fullmatch(r'f:[0-9a-f]{64}:[x-]', spec):
                raise ValueError('Invalid dependency entry')
            if len(parts) > 1 and entries.get('/'.join(parts[:-1])) != 'd':
                raise ValueError('Missing dependency parent directory')
        catalogs[group] = dict(entries)
    return catalogs


def _file_digest(directory, name, before, budget, poll):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, 'rb', buffering=0) as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o7000
                or (info.st_dev, info.st_ino) != (before.st_dev, before.st_ino)
                or info.st_size > min(MAX_FILE, budget[0])):
            raise ValueError('Unsafe or oversized dependency file')
        budget[0] -= info.st_size
        digest = sha256()
        remaining = info.st_size
        while remaining:
            poll()
            data = stream.read(min(remaining, 1024 * 1024))
            if not data:
                raise ValueError('Dependency changed during read')
            digest.update(data)
            remaining -= len(data)
        after = os.fstat(stream.fileno())
        if (after.st_size, after.st_ctime_ns, after.st_mtime_ns) != (info.st_size, info.st_ctime_ns, info.st_mtime_ns):
            raise ValueError('Dependency changed during read')
        return 'f:' + digest.hexdigest() + (':x' if info.st_mode & 0o111 else ':-')


def verify_dependencies(workspace, group, entries, *, authorize):
    """Check exact tree membership, type, content, link text and executable bit.

    Trusted stable workspace and runtime are still required. No path is followed
    through a symlink. The byte budget is per check, not a disk quota.
    """
    authorize()
    if group not in PREFIXES or not isinstance(entries, dict) or not 1 <= len(entries) <= MAX_ENTRIES:
        raise ValueError('Invalid dependency inventory')
    directory = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    seen = set()
    budget = [MAX_BYTES]
    next_poll = monotonic() + 0.5

    def poll():
        nonlocal next_poll
        now = monotonic()
        if now >= next_poll:
            authorize()
            next_poll = now + 0.5

    def walk(fd, parent):
        with os.scandir(fd) as children:
            for child in children:
                poll()
                name = parent + child.name
                if name not in entries or len(seen) >= MAX_ENTRIES:
                    raise ValueError('Unexpected dependency entry')
                _parts(name)
                info = child.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    if entries[name] != 'd':
                        raise ValueError('Dependency type mismatch')
                    nested = os.open(child.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        walk(nested, name + '/')
                    finally:
                        os.close(nested)
                    actual = 'd'
                elif stat.S_ISLNK(info.st_mode):
                    target = os.readlink(child.name, dir_fd=fd)
                    _link(name, target, group)
                    actual = 'l:' + target
                elif stat.S_ISREG(info.st_mode):
                    actual = _file_digest(fd, child.name, info, budget, poll)
                else:
                    raise ValueError('Unsupported dependency file type')
                if actual != entries[name]:
                    raise ValueError('Dependency inventory mismatch')
                seen.add(name)
    try:
        for part in PurePosixPath(PREFIXES[group]).parts:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        walk(directory, '')
        if seen != set(entries):
            raise ValueError('Missing dependency entry')
        authorize()
    finally:
        os.close(directory)
