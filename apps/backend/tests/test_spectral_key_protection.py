from hashlib import sha256

import pytest

from nexus.spectral_key_protection import ENVELOPE_SIZE, HEADER_SIZE, MAGIC, protect_key, unlock_key

PASSWORD = b"test-only-long-passphrase"


@pytest.fixture(scope="module")
def wrapped():
    ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    key = ed.Ed25519PrivateKey.generate()
    fingerprint = sha256(key.public_key().public_bytes_raw()).hexdigest()
    return key, fingerprint, protect_key(key, PASSWORD)


def test_round_trip(wrapped):
    key, fingerprint, envelope = wrapped
    assert len(envelope) == ENVELOPE_SIZE
    assert key.private_bytes_raw() not in envelope
    assert unlock_key(envelope, PASSWORD, expected_fingerprint=fingerprint).private_bytes_raw() == key.private_bytes_raw()


def test_randomized_envelope(wrapped):
    key, _, envelope = wrapped
    assert protect_key(key, PASSWORD) != envelope


@pytest.mark.parametrize("index", [len(MAGIC), HEADER_SIZE - 33, HEADER_SIZE, ENVELOPE_SIZE - 1])
def test_tampering(wrapped, index):
    _, fingerprint, envelope = wrapped
    changed = bytearray(envelope)
    changed[index] ^= 1
    with pytest.raises(ValueError):
        unlock_key(bytes(changed), PASSWORD, expected_fingerprint=fingerprint)


def test_wrong_passphrase(wrapped):
    _, fingerprint, envelope = wrapped
    with pytest.raises(ValueError, match="Cannot unlock"):
        unlock_key(envelope, b"incorrect-long-passphrase", expected_fingerprint=fingerprint)


def test_wrong_identity(wrapped):
    _, _, envelope = wrapped
    with pytest.raises(ValueError, match="identity mismatch"):
        unlock_key(envelope, PASSWORD, expected_fingerprint="0" * 64)


@pytest.mark.parametrize("password", [b"", b"short", b"x" * 1025, "not bytes"])
def test_password_validation(wrapped, password):
    key, fingerprint, envelope = wrapped
    with pytest.raises(ValueError):
        protect_key(key, password)
    with pytest.raises(ValueError):
        unlock_key(envelope, password, expected_fingerprint=fingerprint)


def test_invalid_envelope(wrapped):
    _, fingerprint, envelope = wrapped
    for value in (envelope[:-1], envelope + b"x", b"X" + envelope[1:], bytearray(envelope)):
        with pytest.raises(ValueError):
            unlock_key(value, PASSWORD, expected_fingerprint=fingerprint)
