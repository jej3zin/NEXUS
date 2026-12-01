"""Operator-only encrypted Ed25519 key envelope; no signing, storage or enrollment.

A trusted controller must authorize access, bound concurrent KDF calls and supply
passwords directly from the operator. Never expose unlocked keys to models or IPC.
Python does not guarantee zeroization of secret material in memory.
"""
from hashlib import sha256
import hmac
from os import urandom
import re

from nexus.spectral_seal import VerificationUnavailable

MAGIC = b"NEXUS/Ed25519-key/v1\x00"
SALT_SIZE = 16
NONCE_SIZE = 12
FINGERPRINT_SIZE = 32
KEY_SIZE = 32
TAG_SIZE = 16
HEADER_SIZE = len(MAGIC) + SALT_SIZE + NONCE_SIZE + FINGERPRINT_SIZE
ENVELOPE_SIZE = HEADER_SIZE + KEY_SIZE + TAG_SIZE


def _provider():
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError as error:
        raise VerificationUnavailable("Key protection provider unavailable") from error
    return InvalidTag, Ed25519PrivateKey, AESGCM, Scrypt


def _password(value: bytes) -> bytes:
    if type(value) is not bytes or not 16 <= len(value) <= 1024:
        raise ValueError("Operator passphrase must contain 16 to 1024 bytes")
    return value


def _derive(scrypt, password, salt):
    # Fixed v1 work factor; untrusted envelopes cannot select KDF costs.
    return scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(password)


def protect_key(key, password: bytes) -> bytes:
    """Wrap an already authorized Ed25519 key using an operator passphrase."""
    _password(password)
    _, key_type, cipher, scrypt = _provider()
    if not isinstance(key, key_type):
        raise ValueError("Expected Ed25519 private key")
    salt, nonce = urandom(SALT_SIZE), urandom(NONCE_SIZE)
    fingerprint = sha256(key.public_key().public_bytes_raw()).digest()
    header = MAGIC + salt + nonce + fingerprint
    return header + cipher(_derive(scrypt, password, salt)).encrypt(nonce, key.private_bytes_raw(), header)


def unlock_key(envelope: bytes, password: bytes, *, expected_fingerprint: str):
    """Unlock only for the trusted local caller; this does not authorize signing."""
    _password(password)
    if type(expected_fingerprint) is not str or not re.fullmatch(r"[0-9a-f]{64}", expected_fingerprint):
        raise ValueError("Expected public key fingerprint required")
    if type(envelope) is not bytes or len(envelope) != ENVELOPE_SIZE or not envelope.startswith(MAGIC):
        raise ValueError("Invalid encrypted key envelope")
    salt_end = len(MAGIC) + SALT_SIZE
    nonce_end = salt_end + NONCE_SIZE
    salt, nonce = envelope[len(MAGIC):salt_end], envelope[salt_end:nonce_end]
    fingerprint = envelope[nonce_end:HEADER_SIZE]
    if not hmac.compare_digest(fingerprint, bytes.fromhex(expected_fingerprint)):
        raise ValueError("Encrypted key identity mismatch")
    invalid_tag, key_type, cipher, scrypt = _provider()
    try:
        raw = cipher(_derive(scrypt, password, salt)).decrypt(nonce, envelope[HEADER_SIZE:], envelope[:HEADER_SIZE])
    except invalid_tag as error:
        raise ValueError("Cannot unlock encrypted key") from error
    key = key_type.from_private_bytes(raw)
    if not hmac.compare_digest(sha256(key.public_key().public_bytes_raw()).digest(), fingerprint):
        raise ValueError("Encrypted key identity mismatch")
    return key
