"""Private durable archive of maintenance backup bytes; never replaces a live DB."""
from contextlib import contextmanager
from hashlib import sha256
import os
import re
import stat
from uuid import uuid4

ACTION = "selfdev.backup.archive"
MAX_BYTES = 16 * 1024 * 1024


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid SHA-256")
    return value


@contextmanager
def _directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("Archive directory must be private and owned by maintainer")
        yield fd
    finally:
        os.close(fd)


def store_snapshot(guardian, directory, data, expected_digest):
    """Publish a verified byte copy without overwriting any existing archive.

    Directory and digest must come from a trusted maintenance controller.
    This checks bytes, not the backup's origin or database semantics.
    """
    guardian.require(ACTION)
    digest = _digest(expected_digest)
    if type(data) is not bytes or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Invalid archive size")
    if sha256(data).hexdigest() != digest:
        raise ValueError("Archive digest mismatch")
    name = digest + ".sqlite"
    temporary = ".pending-" + uuid4().hex
    with _directory(directory) as fd:
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=fd)
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            guardian.require(ACTION)
            os.link(temporary, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=fd)
        os.fsync(fd)
    return {"archive_id": digest, "bytes": len(data), "live_database_changed": False}


def read_snapshot(guardian, directory, archive_id):
    """Read only a private regular archive file and verify its content digest."""
    guardian.require(ACTION)
    digest = _digest(archive_id)
    with _directory(directory) as fd:
        handle = os.open(digest + ".sqlite", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=fd)
        with os.fdopen(handle, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1
                    or not 0 < info.st_size <= MAX_BYTES):
                raise PermissionError("Unsafe archive file")
            data = stream.read(MAX_BYTES + 1)
    if not 0 < len(data) <= MAX_BYTES or sha256(data).hexdigest() != digest:
        raise ValueError("Archive digest mismatch")
    guardian.require(ACTION)
    return data
