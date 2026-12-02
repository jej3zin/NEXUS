"""Local storage of encrypted key envelopes, for a trusted human controller only.

The controller supplies an existing private directory under trusted ancestors.
This module neither authenticates envelopes nor grants authority to use keys.
"""
import hmac
import os
import re
import secrets
import stat
from contextlib import contextmanager

from nexus.spectral_key_protection import ENVELOPE_SIZE, HEADER_SIZE, MAGIC


def _name(fingerprint: str) -> str:
    if type(fingerprint) is not str or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ValueError("Invalid fingerprint")
    return fingerprint + ".key"


def _validate(envelope: bytes, fingerprint: str) -> None:
    _name(fingerprint)
    if type(envelope) is not bytes or len(envelope) != ENVELOPE_SIZE or not envelope.startswith(MAGIC):
        raise ValueError("Invalid encrypted envelope")
    if not hmac.compare_digest(envelope[HEADER_SIZE - 32:HEADER_SIZE], bytes.fromhex(fingerprint)):
        raise ValueError("Envelope identity mismatch")


@contextmanager
def _directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("Key directory must be private and owned by operator")
        yield fd
    finally:
        os.close(fd)


def store_envelope(directory, fingerprint: str, envelope: bytes) -> None:
    """Publish a new envelope without overwriting any existing entry."""
    _validate(envelope, fingerprint)
    name = _name(fingerprint)
    with _directory(directory) as root:
        temporary = ".pending-" + secrets.token_hex(16)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=root)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb", closefd=False) as stream:
                stream.write(envelope)
                stream.flush()
                os.fsync(fd)
            os.link(temporary, name, src_dir_fd=root, dst_dir_fd=root, follow_symlinks=False)
        finally:
            os.close(fd)
            os.unlink(temporary, dir_fd=root)
        os.fsync(root)


def load_envelope(directory, fingerprint: str) -> bytes:
    """Read a bounded encrypted envelope, rejecting unsafe file metadata."""
    name = _name(fingerprint)
    with _directory(directory) as root:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=root)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
                    or info.st_size != ENVELOPE_SIZE):
                raise PermissionError("Unsafe encrypted key file")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                envelope = stream.read(ENVELOPE_SIZE + 1)
            _validate(envelope, fingerprint)
            return envelope
        finally:
            os.close(fd)
