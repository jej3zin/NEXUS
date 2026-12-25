"""Internal inventory primitive; not an authorization or public API."""
from dataclasses import dataclass
import os
import stat
from time import monotonic

from .library_volume_handle import pin_volume, mount_id_matches
from pathlib import Path


@dataclass(frozen=True)
class InventoryEntry:
    path: bytes
    size: int
    mtime_ns: int
    inode: int
    ctime_ns: int


@dataclass(frozen=True)
class InventoryResult:
    entries: tuple[InventoryEntry, ...]
    complete: bool
    reason: str | None


def _mount_id(fd):
    with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as stream:
        ids = [int(line.split()[1]) for line in stream if line.startswith("mnt_id:")]
    if len(ids) != 1:
        raise RuntimeError("Unknown mount identity")
    return ids[0]


def scan_volume(uuid, mountpoint, *, cancelled, max_entries=1000,
                max_depth=16, timeout_seconds=5):
    """Scan only a trusted configured volume; caller must enforce Guardian.

    Incomplete results are never evidence of missing files.
    """
    if (type(max_entries) is not int or not 1 <= max_entries <= 10000
            or type(max_depth) is not int or not 0 <= max_depth <= 32
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 60):
        raise ValueError("Invalid inventory budget")
    entries = []
    visited = 0
    deadline = monotonic() + timeout_seconds
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    reason = None

    def stop():
        if cancelled():
            return "cancelled"
        if monotonic() >= deadline:
            return "timeout"
        return None

    def walk(fd, prefix, depth, device, mount_id):
        nonlocal visited, reason
        before = os.fstat(fd)
        with os.scandir(fd) as iterator:
            for entry in iterator:
                reason = stop()
                if reason:
                    return
                if visited >= max_entries:
                    reason = "entry_limit"
                    return
                visited += 1
                name = os.fsencode(entry.name)
                relative = prefix + b"/" + name if prefix else name
                meta = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if meta.st_dev != device:
                    reason = "foreign_device"
                    return
                if stat.S_ISLNK(meta.st_mode):
                    continue
                if stat.S_ISDIR(meta.st_mode):
                    if depth >= max_depth:
                        reason = "depth_limit"
                        return
                    child = os.open(name, flags, dir_fd=fd)
                    try:
                        current = os.fstat(child)
                        if ((current.st_dev, current.st_ino) != (meta.st_dev, meta.st_ino)
                                or _mount_id(child) != mount_id):
                            reason = "directory_changed"
                            return
                        walk(child, relative, depth + 1, device, mount_id)
                    finally:
                        os.close(child)
                    if reason:
                        return
                elif stat.S_ISREG(meta.st_mode):
                    # O_PATH does not open the file for reading or execution.
                    handle = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                    try:
                        current = os.fstat(handle)
                        if (not stat.S_ISREG(current.st_mode)
                                or (current.st_dev, current.st_ino, current.st_size,
                                    current.st_mtime_ns, current.st_ctime_ns)
                                != (meta.st_dev, meta.st_ino, meta.st_size,
                                    meta.st_mtime_ns, meta.st_ctime_ns)
                                or _mount_id(handle) != mount_id):
                            reason = "file_changed"
                            return
                        entries.append(InventoryEntry(relative, current.st_size,
                            current.st_mtime_ns, current.st_ino, current.st_ctime_ns))
                    finally:
                        os.close(handle)

        after = os.fstat(fd)
        if (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
            reason = "directory_changed"

    try:
        reason = stop()
        if not reason:
            with pin_volume(uuid, mountpoint) as root:
                walk(root, b"", 0, os.fstat(root).st_dev, _mount_id(root))
                reason = reason or stop()
                if not mount_id_matches(root, Path(mountpoint)):
                    reason = "mount_changed"
    except (OSError, RuntimeError, ValueError):
        reason = "unavailable"
    return InventoryResult(tuple(entries), reason is None, reason)
