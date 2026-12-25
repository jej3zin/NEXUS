"""Linux internal verified hashing; Guardian authorization belongs to caller."""
import os
import stat
from pathlib import Path
from .library_inventory import _mount_id
from .library_volume_handle import pin_volume, mount_id_matches
from .library_hash import HashResult, hash_descriptor

def verified_hash(uuid, mountpoint, entry, *, cancelled, max_bytes, timeout_seconds=30):
    path = entry.path
    if type(path) is not bytes or b"\x00" in path:
        raise ValueError("Invalid path")
    parts = path.split(b"/")
    if any(part in (b"", b".", b"..") for part in parts) or len(parts) > 33:
        raise ValueError("Invalid path")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    opened = []
    def matches(meta, device):
        return stat.S_ISREG(meta.st_mode) and (
            meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns
        ) == (device, entry.inode, entry.size, entry.mtime_ns, entry.ctime_ns)
    try:
        if cancelled():
            return HashResult("cancelled")
        with pin_volume(uuid, mountpoint) as root:
            device = os.fstat(root).st_dev
            mount_id = _mount_id(root)
            parent = root
            for part in parts[:-1]:
                if cancelled():
                    return HashResult("cancelled")
                parent = os.open(part, flags, dir_fd=parent)
                opened.append(parent)
                if os.fstat(parent).st_dev != device or _mount_id(parent) != mount_id:
                    return HashResult("changed")
            handle = os.open(parts[-1], os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
            opened.append(handle)
            if not matches(os.fstat(handle), device) or _mount_id(handle) != mount_id:
                return HashResult("changed")
            # Reopen the pinned regular inode, not the mutable source pathname.
            fd = os.open(f"/proc/self/fd/{handle}", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            opened.append(fd)
            if not matches(os.fstat(fd), device) or _mount_id(fd) != mount_id:
                return HashResult("changed")
            result = hash_descriptor(fd, cancelled=cancelled, max_bytes=max_bytes,
                                     timeout_seconds=timeout_seconds)
            if result.status != "complete":
                return result
            if (not matches(os.fstat(fd), device)
                    or not matches(os.stat(parts[-1], dir_fd=parent, follow_symlinks=False), device)
                    or not mount_id_matches(root, Path(mountpoint))):
                return HashResult("changed")
            # Rewalk from root to reject renamed or substituted ancestor directories.
            check_parent = root
            for part in parts[:-1]:
                check_parent = os.open(part, flags, dir_fd=check_parent)
                opened.append(check_parent)
                if os.fstat(check_parent).st_dev != device or _mount_id(check_parent) != mount_id:
                    return HashResult("changed")
            if not matches(os.stat(parts[-1], dir_fd=check_parent, follow_symlinks=False), device):
                return HashResult("changed")
            if cancelled():
                return HashResult("cancelled")
            return result
    except (OSError, RuntimeError):
        return HashResult("unavailable")
    finally:
        for fd in reversed(opened):
            os.close(fd)
