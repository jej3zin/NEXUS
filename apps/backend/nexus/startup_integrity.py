"""Deterministic inventory of a private, quiesced release tree.

A trusted provisioning process must retain the resulting digest outside the
release. This is integrity checking, not proof of build provenance or a sandbox.
"""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat

MAX_ENTRIES = 100_000
MAX_BYTES = 8 * 1024**3


def tree_digest(root: Path, check=lambda: None) -> str:
    root = Path(root)
    digest = hashlib.sha256()
    count = total = 0

    def add(entry):
        digest.update(json.dumps(entry, ensure_ascii=True, separators=(',', ':')).encode('ascii') + b'\n')

    def check_metadata(meta):
        if meta.st_uid != os.getuid() or meta.st_mode & 0o022 or meta.st_mode & 0o7000:
            raise PermissionError('Unsafe release ownership or mode')

    def walk(fd, prefix):
        nonlocal count, total
        before_dir = os.fstat(fd)
        check_metadata(before_dir)
        for name in sorted(os.listdir(fd)):
            check()
            count += 1
            if count > MAX_ENTRIES:
                raise ValueError('Release exceeds entry limit')
            relative = prefix + name
            meta = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if not (stat.S_ISDIR(meta.st_mode) or stat.S_ISREG(meta.st_mode)):
                raise ValueError('Release contains links or special files')
            check_metadata(meta)
            mode = stat.S_IMODE(meta.st_mode)
            if stat.S_ISDIR(meta.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    add(['directory', relative, mode])
                    walk(child, relative + '/')
                finally:
                    os.close(child)
            elif stat.S_ISREG(meta.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                with os.fdopen(child, 'rb') as stream:
                    before = os.fstat(stream.fileno())
                    check_metadata(before)
                    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_ino != meta.st_ino or before.st_dev != meta.st_dev:
                        raise ValueError('Unsafe or replaced release file')
                    if before.st_size > MAX_BYTES - total:
                        raise ValueError('Release exceeds byte limit')
                    file_hash = hashlib.sha256()
                    size = 0
                    while chunk := stream.read(1024 * 1024):
                        check()
                        size += len(chunk)
                        if size > before.st_size or size > MAX_BYTES - total:
                            raise ValueError('Release file grew during verification')
                        file_hash.update(chunk)
                    after = os.fstat(stream.fileno())
                    if size != before.st_size or (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
                        raise ValueError('Release file changed during verification')
                    total += size
                    add(['file', relative, stat.S_IMODE(before.st_mode), size, file_hash.hexdigest()])
            else:
                raise ValueError('Release contains links or special files')
        after_dir = os.fstat(fd)
        if (before_dir.st_mtime_ns, before_dir.st_ctime_ns) != (after_dir.st_mtime_ns, after_dir.st_ctime_ns):
            raise ValueError('Release directory changed during verification')

    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check()
        walk(fd, '')
        check()
    finally:
        os.close(fd)
    return digest.hexdigest()


def verify_release(root: Path, expected: str, check=lambda: None) -> None:
    if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Invalid trusted release digest')
    if not hmac.compare_digest(tree_digest(root, check), expected):
        raise PermissionError('Release integrity mismatch')
