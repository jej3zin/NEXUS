"""Release pointer primitives for a trusted installer; never mutate the Git worktree."""
import os
from pathlib import Path
import re
import uuid


def release_path(root: Path, sha: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid release SHA")
    releases = root.resolve(strict=True) / "releases"
    if releases.is_symlink():
        raise ValueError("Symlink release directory")
    target = releases / sha
    if target.is_symlink() or not target.is_dir():
        raise ValueError("Release not staged")
    return target


def selected(root: Path) -> str:
    pointer = root / "current"
    if not pointer.is_symlink():
        raise ValueError("No managed current release")
    match = re.fullmatch(r"releases/([0-9a-f]{40})", os.readlink(pointer))
    if not match:
        raise ValueError("Invalid current release")
    sha = match.group(1)
    release_path(root, sha)
    return sha


def switch_release(root: Path, expected: str, target: str) -> None:
    """Caller must hold exclusive deployment lock and verify trusted evidence."""
    root = root.resolve(strict=True)
    if selected(root) != expected:
        raise ValueError("Current release changed")
    release_path(root, target)
    temporary = root / (".current-" + uuid.uuid4().hex)
    try:
        temporary.symlink_to(Path("releases") / target)
        os.replace(temporary, root / "current")
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        temporary.unlink(missing_ok=True)


def rollback(root: Path, failed: str, previous: str) -> None:
    switch_release(root, failed, previous)
