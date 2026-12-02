"""Manage the Foundation bearer in the private POSIX data directory."""

import argparse
from contextlib import contextmanager, nullcontext
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat


def data_root():
    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus" / "foundation"
    if not root.is_absolute():
        raise ValueError("Foundation data directory must be absolute")
    return root


@contextmanager
def token_directory(root, *, create=False):
    if create:
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if os.fstat(fd).st_uid != os.getuid():
            raise PermissionError("Unsafe Foundation data directory")
        os.fchmod(fd, 0o700)
        yield fd
    finally:
        os.close(fd)


def read_token(directory):
    fd = os.open("api-token", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as handle:
        meta = os.fstat(fd)
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077
                or meta.st_nlink != 1):
            raise PermissionError("Unsafe Foundation token")
        raw = handle.read(67)
    token = raw.removesuffix(b"\n")
    if raw.endswith(b"\r\n"):
        token = token[:-1]
    if len(raw) > 66 or not re.fullmatch(b"[0-9a-f]{64}", token):
        raise ValueError("Invalid Foundation token")
    return token.decode("ascii")


def publish_token(directory, *, replace):
    name = ".api-token-" + secrets.token_hex(12)
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as handle:
            handle.write(secrets.token_hex(32))
            handle.flush()
            os.fsync(handle.fileno())
        if replace:
            os.replace(name, "api-token", src_dir_fd=directory, dst_dir_fd=directory)
        else:
            try:
                os.link(name, "api-token", src_dir_fd=directory, dst_dir_fd=directory)
            except FileExistsError:
                pass
    finally:
        try:
            os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass
    os.fsync(directory)


@contextmanager
def private_lock(directory, name):
    """Acquire a nonblocking lease in an already opened private directory."""
    import fcntl
    fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=directory)
    try:
        meta = os.fstat(fd)
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                or meta.st_mode & 0o077 or meta.st_nlink != 1):
            raise PermissionError("Unsafe Foundation lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


@contextmanager
def backend_credential(root, *, serving=False):
    import fcntl
    with token_directory(root, create=True) as directory:
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            # Other backends hold shared locks through shutdown. A concurrent
            # initializer or rotator holds an exclusive lock only for publication.
            fcntl.flock(directory, fcntl.LOCK_SH)
        else:
            try:
                read_token(directory)
            except FileNotFoundError:
                publish_token(directory, replace=False)
            fcntl.flock(directory, fcntl.LOCK_SH)
        # Read after acquiring the lifetime lock, including after a downgrade.
        # Stop, approvals and in-flight revocations belong to one API process.
        # Native clients still share it, and token status remains readable.
        with private_lock(directory, ".backend.lock") if serving else nullcontext():
            yield read_token(directory)


def rotate_token(root):
    import fcntl
    with token_directory(root) as directory:
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Encerre o backend Foundation antes de trocar a credencial.") from error
        read_token(directory)
        publish_token(directory, replace=True)
        return fingerprint(read_token(directory))


def fingerprint(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()[:16]


def main():
    parser = argparse.ArgumentParser(description="Consultar ou rotacionar o token local do Foundation.")
    parser.add_argument("action", choices=["status", "rotate"])
    args = parser.parse_args()
    try:
        root = data_root()
        if args.action == "rotate":
            value = rotate_token(root)
        else:
            import fcntl
            with token_directory(root) as directory:
                fcntl.flock(directory, fcntl.LOCK_SH)
                value = fingerprint(read_token(directory))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"NEXUS: {error}\n")
    print("Impressão digital do token (SHA-256 abreviado):", value)


if __name__ == "__main__":
    main()
