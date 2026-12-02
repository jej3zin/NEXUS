"""Prepare private source-only workspaces from an independently trusted manifest.

No dependency installation, Git execution, runtime activation or network access.
Manifest authenticity, completeness and source quiescence are caller obligations.
"""
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import tempfile

from nexus.selfdev_startup_integrity import MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES, _relative
from nexus.selfdev_validation_plan import CHECKS

ACTION = "selfdev.startup.snapshot"


def _directory(path):
    path = Path(path)
    if not path.is_absolute() or path == Path('/') or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("Expected canonical absolute directory")
    return path


def _read_verified(root_fd, parts, expected, remaining):
    directory = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, 'rb', buffering=0) as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > min(remaining, MAX_FILE_BYTES):
                raise ValueError("Unsafe source or exceeded snapshot budget")
            data = source.read(before.st_size)
            after = os.fstat(source.fileno())
            if (len(data) != before.st_size or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns
                    or sha256(data).hexdigest() != expected):
                raise ValueError("Source differs from trusted manifest")
            return data
    finally:
        os.close(directory)


def prepare_source_workspaces(source, destination, manifest, *, guardian):
    """Return fresh source copies only; failed preparation is never returned.

    Private destination and source paths must be stable under trusted control.
    On failure, partial output stays private for explicit maintenance cleanup.
    """
    guardian.require(ACTION)
    source, destination = _directory(source), _directory(destination)
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError("Source and workspace destination must be separate")
    meta = destination.stat()
    if meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError("Private workspace destination required")
    if not isinstance(manifest, dict) or not 1 <= len(manifest) <= MAX_FILES:
        raise ValueError("Bounded nonempty manifest required")
    entries = []
    for name, digest in manifest.items():
        parts = _relative(name)
        if any(part.startswith('.') or part in {'node_modules', 'target', '__pycache__', 'dist'} for part in parts):
            raise ValueError("Private or generated source path")
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError("Invalid source digest")
        entries.append((parts, digest))
    root = Path(tempfile.mkdtemp(prefix='startup-', dir=destination))
    workspaces = {check.name: root / check.name for check in CHECKS}
    for path in workspaces.values():
        path.mkdir(mode=0o700)
    remaining = MAX_TOTAL_BYTES
    root_fd = os.open(source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for parts, digest in sorted(entries):
            guardian.require(ACTION)
            data = _read_verified(root_fd, parts, digest, remaining)
            remaining -= len(data)
            for workspace in workspaces.values():
                guardian.require(ACTION)
                target = workspace.joinpath(*parts)
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'wb') as output:
                    output.write(data)
    finally:
        os.close(root_fd)
    guardian.require(ACTION)
    return workspaces
