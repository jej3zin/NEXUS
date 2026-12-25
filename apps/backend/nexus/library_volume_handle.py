"""Pinned Linux volume directory handles. No mutation or Guardian authorization."""
from contextlib import contextmanager
import os
import stat
from pathlib import Path

from .library_volumes import inspect_volume, _unescape


def mount_id_matches(fd: int, path: Path) -> bool:
    """Compare the pinned mount ID with the currently visible mount."""
    try:
        ids = [int(line.split()[1]) for line in
               Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
               if line.startswith("mnt_id:")]
        matches = []
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            fields = line.split(" - ", 1)[0].split()
            if _unescape(fields[4]) == str(path):
                matches.append(int(fields[0]))
        return len(ids) == 1 and ids == matches
    except (OSError, ValueError, IndexError):
        return False


@contextmanager
def pin_volume(uuid: str, mountpoint: str):
    """Yield a borrowed directory fd; callers must not close or mutate through it."""
    if inspect_volume(uuid, mountpoint)["status"] != "available":
        raise RuntimeError("Library volume unavailable")
    path = Path(mountpoint)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open("/", flags)
    try:
        for component in path.parts[1:]:
            next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        pinned = os.fstat(fd)
        current = os.stat(path, follow_symlinks=False)
        device = (Path("/dev/disk/by-uuid") / uuid).stat()
        if (not stat.S_ISDIR(pinned.st_mode)
                or not stat.S_ISBLK(device.st_mode)
                or pinned.st_dev != device.st_rdev
                or (pinned.st_dev, pinned.st_ino) != (current.st_dev, current.st_ino)
                or not mount_id_matches(fd, path)
                or inspect_volume(uuid, mountpoint)["status"] != "available"):
            raise RuntimeError("Library volume identity changed")
        yield fd
    finally:
        os.close(fd)
