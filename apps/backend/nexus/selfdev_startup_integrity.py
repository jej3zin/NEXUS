"""Bounded, read-only comparison against a trusted source manifest.

The manifest and root must be supplied by an independent maintainer. This
checks listed files only, not completeness, provenance or the running binary.
"""
from hashlib import sha256
import os
from pathlib import Path, PurePosixPath
import re
import stat

MAX_FILES = 4096
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024


def _relative(value):
    if not isinstance(value, str) or len(value) > 512 or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", value):
        raise ValueError("Invalid manifest path")
    parts = PurePosixPath(value).parts
    if any(part in (".", "..") for part in value.split("/")) or parts[:2] not in (("apps", "backend"), ("apps", "desktop")) or len(parts) < 3:
        raise ValueError("Manifest path outside Foundation")
    return parts


def _digest(root_fd, parts, budget):
    directory = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb", buffering=0) as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise OSError("Not an independent regular file")
            if before.st_size > min(MAX_FILE_BYTES, budget[0]):
                raise ValueError("Source exceeds inspection budget")
            # Reserve the requested bytes before reading, even on a failed read.
            budget[0] -= before.st_size
            data = source.read(before.st_size)
            after = os.fstat(source.fileno())
            if len(data) != before.st_size or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise OSError("Source changed during inspection")
            return sha256(data).hexdigest(), len(data)
    finally:
        os.close(directory)


def inspect_manifest(root, manifest):
    """Compare listed Foundation source files without importing or executing them."""
    root = Path(root)
    if not root.is_absolute() or not isinstance(manifest, dict) or not 1 <= len(manifest) <= MAX_FILES:
        raise ValueError("Absolute root and bounded nonempty manifest required")
    entries = []
    for name, expected in manifest.items():
        parts = _relative(name)
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("Invalid SHA-256 digest")
        entries.append((name, parts, expected))
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    budget = [MAX_TOTAL_BYTES]
    checked = 0
    matched, mismatched, unavailable = [], [], []
    try:
        for name, parts, expected in sorted(entries):
            try:
                actual, size = _digest(root_fd, parts, budget)
            except (OSError, ValueError):
                unavailable.append(name)
                continue
            checked += size
            (matched if actual == expected else mismatched).append(name)
    finally:
        os.close(root_fd)
    return {"matched": matched, "mismatched": mismatched, "unavailable": unavailable,
            "all_listed_files_match": len(matched) == len(entries),
            "bytes_checked": checked, "bytes_reserved": MAX_TOTAL_BYTES - budget[0],
            "manifest_completeness_verified": False, "runtime_verified": False}


def source_integrity_outcome(root, manifest):
    """Conservatively map partial source evidence to a startup check outcome."""
    report = inspect_manifest(root, manifest)
    # Matching a subset is not proof of the integrity of the installed runtime.
    return "failed" if report["mismatched"] else "unavailable"
