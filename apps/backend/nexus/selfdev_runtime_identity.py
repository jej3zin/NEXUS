"""Bounded read-only fingerprint of an independently provisioned runtime tree.

Requires a stable root-controlled tree. This is not runtime attestation.
"""
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import stat
from time import monotonic

MAX_ENTRIES = 150_000
MAX_BYTES = 4 * 1024**3
MAX_DEPTH = 64


def require_runtime_approval(value):
    """A job must bind an independently approved runtime digest before execution."""
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value):
        raise PermissionError('Approved runtime digest required')
    return value


def runtime_digest(root, *, authorize):
    authorize()
    root = Path(root)
    if not root.is_absolute() or root == Path('/') or root.resolve(strict=True) != root:
        raise ValueError('Canonical runtime root required')
    digest = sha256(b'nexus-runtime-tree-v1\n')
    count, remaining = 0, MAX_BYTES
    next_poll = monotonic()

    def poll():
        nonlocal next_poll
        now = monotonic()
        if now >= next_poll:
            authorize()
            next_poll = now + 0.5

    def metadata(info):
        return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
                info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def record(path, info, kind, content=''):
        nonlocal count
        count += 1
        if count > MAX_ENTRIES:
            raise ValueError('Runtime entry budget exceeded')
        digest.update(json.dumps([os.fsencode(path).hex(), kind, stat.S_IMODE(info.st_mode),
                                  info.st_uid, info.st_gid, content], separators=(',', ':')).encode('ascii') + b'\n')

    def protected(info, device):
        if info.st_uid != 0 or info.st_dev != device:
            raise PermissionError('Runtime entry is not root-controlled on the same device')
        if not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o7022:
            raise PermissionError('Runtime entry has writable or special mode')

    def walk(fd, path, depth, device):
        nonlocal remaining
        if depth > MAX_DEPTH:
            raise ValueError('Runtime depth exceeded')
        before = os.fstat(fd)
        protected(before, device)
        record(path, before, 'directory')
        with os.scandir(fd) as entries:
            names = []
            for entry in entries:
                poll()
                if len(names) >= MAX_ENTRIES - count:
                    raise ValueError('Runtime entry budget exceeded')
                names.append(entry.name)
        for name in sorted(names, key=os.fsencode):
            poll()
            relative = path + '/' + name if path else name
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            protected(info, device)
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    if metadata(os.fstat(child)) != metadata(info):
                        raise ValueError('Runtime directory changed')
                    walk(child, relative, depth + 1, device)
                finally:
                    os.close(child)
            elif stat.S_ISLNK(info.st_mode):
                target = os.readlink(name, dir_fd=fd)
                record(relative, info, 'symlink', os.fsencode(target).hex())
            elif stat.S_ISREG(info.st_mode):
                if info.st_nlink != 1 or info.st_size > remaining:
                    raise ValueError('Runtime file or byte budget exceeded')
                remaining -= info.st_size
                child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                with os.fdopen(child, 'rb', buffering=0) as stream:
                    if metadata(os.fstat(stream.fileno())) != metadata(info):
                        raise ValueError('Runtime file changed')
                    file_digest, unread = sha256(), info.st_size
                    while unread:
                        poll()
                        data = stream.read(min(unread, 1024*1024))
                        if not data:
                            raise ValueError('Runtime file changed')
                        unread -= len(data)
                        file_digest.update(data)
                    if metadata(os.fstat(stream.fileno())) != metadata(info):
                        raise ValueError('Runtime file changed')
                record(relative, info, 'file', file_digest.hexdigest())
            else:
                raise ValueError('Unsupported runtime entry')
            if metadata(os.stat(name, dir_fd=fd, follow_symlinks=False)) != metadata(info):
                raise ValueError('Runtime entry changed')
        if metadata(os.fstat(fd)) != metadata(before):
            raise ValueError('Runtime directory changed')

    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        walk(fd, '', 0, info.st_dev)
        if metadata(root.lstat()) != metadata(info):
            raise ValueError('Runtime root changed')
        authorize()
        return digest.hexdigest()
    finally:
        os.close(fd)
