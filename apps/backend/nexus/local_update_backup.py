"""Trusted pre-deployment SQLite snapshot; does not restore live databases."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile


def snapshot_database(source: Path, destination: Path) -> str:
    source = source.resolve(strict=True)
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".backup-", dir=destination.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(temporary)) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise RuntimeError("Backup integrity check failed")
        with temporary.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
        fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return digest
    finally:
        temporary.unlink(missing_ok=True)


def recover_database(snapshot: Path, destination: Path, expected_sha256: str) -> str:
    """Recover into a NEW path; never overwrite an active database."""
    import hmac
    snapshot = snapshot.resolve(strict=True)
    with snapshot.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if not hmac.compare_digest(actual, expected_sha256):
        raise ValueError("Snapshot digest mismatch")
    return snapshot_database(snapshot, destination)
