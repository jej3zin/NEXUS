"""Trusted pre-deployment snapshots using the canonical Foundation backup."""
import hashlib
import hmac
import os
from pathlib import Path
import re
import shutil
import stat
from tempfile import TemporaryDirectory

from nexus.database_backup import copy_database


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def snapshot_database(source: Path, destination: Path) -> str:
    """Publish a new verified SQLite snapshot, never overwrite live data."""
    source = Path(source)
    destination = Path(destination).absolute()
    meta = source.lstat()
    if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid():
        raise PermissionError("Unsafe snapshot source")
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Managed callers hold the lifecycle lock and keep Guardian separate.
    # Preserve historical schemas for upgrade; canonical backup checks them.
    copy_database(source, destination)
    return _digest(destination)


def recover_database(snapshot: Path, destination: Path, expected_sha256: str) -> str:
    """Verify the exact bytes recovered into a new Foundation database."""
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Invalid snapshot digest")
    snapshot = Path(snapshot)
    destination = Path(destination).absolute()
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".verified-recovery-", dir=destination.parent) as staging:
        verified = Path(staging) / "snapshot.db"
        fd = os.open(snapshot, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as src:
            meta = os.fstat(src.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid():
                raise PermissionError("Unsafe recovery source")
            with verified.open("xb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
                os.fchmod(dst.fileno(), 0o600)
        if not hmac.compare_digest(_digest(verified), expected_sha256):
            raise ValueError("Snapshot digest mismatch")
        return snapshot_database(verified, destination)
