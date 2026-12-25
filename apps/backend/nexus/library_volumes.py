"""Read-only Linux library volume identity checks; not write authorization."""
import os
import re
import stat
from pathlib import Path

_UUID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,127}", re.ASCII)
_ESCAPE = re.compile(r"\\([0-7]{3})")


def _unescape(value):
    return _ESCAPE.sub(lambda match: chr(int(match[1], 8)), value)


def inspect_volume(uuid: str, mountpoint: str) -> dict:
    """Fail closed on missing, ambiguous or mismatched mount identity."""
    def result(status):
        return {"status": status, "uuid": uuid, "mountpoint": mountpoint}

    if not isinstance(uuid, str) or not _UUID.fullmatch(uuid):
        return result("blocked")
    if not isinstance(mountpoint, str) or "\x00" in mountpoint:
        return result("blocked")
    path = Path(mountpoint)
    if not path.is_absolute() or path == Path("/") or ".." in path.parts:
        return result("blocked")
    try:
        device = Path("/dev/disk/by-uuid") / uuid
        try:
            info = device.stat()
        except FileNotFoundError:
            return result("disconnected")
        if not stat.S_ISBLK(info.st_mode):
            return result("blocked")
        if path.resolve(strict=True) != path:
            return result("blocked")
        # Reject the root filesystem device even if mounted at another path.
        if info.st_rdev == os.stat('/').st_dev:
            return result("blocked")
        expected = (os.major(info.st_rdev), os.minor(info.st_rdev))
        matches = []
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            left, right = line.split(" - ", 1)
            fields = left.split()
            if _unescape(fields[4]) == str(path):
                matches.append((tuple(map(int, fields[2].split(":"))), fields[3], right.split()[0]))
        if len(matches) != 1:
            return result("blocked")
        actual, root, filesystem = matches[0]
        if actual != expected or root != "/" or filesystem not in {"ext4", "exfat"}:
            return result("blocked")
        current = path.stat()
        if (os.major(current.st_dev), os.minor(current.st_dev)) != expected:
            return result("blocked")
        return result("available")
    except (OSError, ValueError, IndexError, RuntimeError):
        return result("blocked")


def inspect_capacity(uuid: str, mountpoint: str, *, reserve_bytes: int,
                     requested_bytes: int = 0) -> dict:
    """Advisory capacity only; never authorizes or performs writes."""
    identity = inspect_volume(uuid, mountpoint)
    if identity["status"] != "available":
        return identity
    if any(type(value) is not int or value < 0
           for value in (reserve_bytes, requested_bytes)):
        return {**identity, "status": "blocked", "reason": "invalid_capacity_request"}
    try:
        from .library_volume_handle import pin_volume, mount_id_matches
        with pin_volume(uuid, mountpoint) as fd:
            stats = os.fstatvfs(fd)
            if (not mount_id_matches(fd, Path(mountpoint))
                    or inspect_volume(uuid, mountpoint)["status"] != "available"):
                return {**identity, "status": "blocked", "reason": "identity_changed"}
        if stats.f_frsize <= 0 or not 0 <= stats.f_bavail <= stats.f_blocks:
            return {**identity, "status": "blocked", "reason": "invalid_capacity"}
        free = stats.f_bavail * stats.f_frsize
        total = stats.f_blocks * stats.f_frsize
        readonly = bool(stats.f_flag & os.ST_RDONLY)
        sufficient = free >= reserve_bytes + requested_bytes
        return {**identity, "status": "blocked" if readonly or not sufficient else "available",
                "reason": "read_only" if readonly else "insufficient_space" if not sufficient else None,
                "total_bytes": total, "available_bytes": free,
                "reserve_bytes": reserve_bytes, "requested_bytes": requested_bytes}
    except (OSError, ValueError, OverflowError, RuntimeError):
        return {**identity, "status": "blocked", "reason": "capacity_unavailable"}
