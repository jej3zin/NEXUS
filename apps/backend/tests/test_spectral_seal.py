from hashlib import sha256
import builtins
import json

import pytest

from nexus.spectral_seal import (
    DOMAIN, MAX_ARTIFACT, MAX_MANIFEST, VerificationUnavailable,
    canonical_manifest, parse_manifest, verify_seal,
)


def fields():
    return {
        "schema": "nexus.seal.v1", "instance_id": "12345678-1234-4234-8234-123456789abc",
        "generation": "NX-001", "version": "1.0.0", "created_at": "2026-11-30T00:00:00Z",
        "sha256": sha256(b"document").hexdigest(), "key_sha256": "0" * 64,
    }


@pytest.fixture
def signed():
    ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    key = ed.Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw()
    data = fields()
    data["key_sha256"] = sha256(public).hexdigest()
    raw = canonical_manifest(data)
    return key, public, raw, key.sign(DOMAIN + raw)


def test_canonical_order():
    data = fields()
    raw = canonical_manifest(data)
    assert canonical_manifest(dict(reversed(list(data.items())))) == raw
    assert parse_manifest(raw) == data


@pytest.mark.parametrize("change", [
    {"schema": "other"}, {"generation": "NX-000"}, {"instance_id": "invalid"},
    {"version": "a b"}, {"created_at": "2026-02-30T00:00:00Z"},
    {"sha256": "a"}, {"key_sha256": "A" * 64}, {"extra": "x"}, {"version": True},
])
def test_reject_invalid_fields(change):
    with pytest.raises(ValueError):
        canonical_manifest(fields() | change)


@pytest.mark.parametrize("raw", [b"[]", b"{}", b"\xff", b"x" * (MAX_MANIFEST + 1), b""])
def test_reject_invalid_bytes(raw):
    with pytest.raises(ValueError):
        parse_manifest(raw)


def test_reject_duplicate_and_noncanonical():
    raw = canonical_manifest(fields())
    for bad in (raw[:-1] + b',"version":"1.0.0"}', json.dumps(fields()).encode()):
        with pytest.raises(ValueError):
            parse_manifest(bad)


def test_valid_integrity_not_trust(signed):
    _, public, raw, sig = signed
    result = verify_seal(raw, b"document", public, sig)
    assert result.integrity_valid and result.trust == "not_evaluated"


def test_altered_artifact(signed):
    _, public, raw, sig = signed
    result = verify_seal(raw, b"changed", public, sig)
    assert result.signature_valid and not result.artifact_matches and not result.integrity_valid


@pytest.mark.parametrize("change", [{"version": "2.0"}, {"generation": "NX-002"}, {"key_sha256": "1" * 64}])
def test_altered_manifest(signed, change):
    _, public, raw, sig = signed
    altered = canonical_manifest(parse_manifest(raw) | change)
    assert not verify_seal(altered, b"document", public, sig).integrity_valid


def test_wrong_key_and_domain(signed):
    key, public, raw, sig = signed
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    other = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
    assert not verify_seal(raw, b"document", other, sig).integrity_valid
    assert not verify_seal(raw, b"document", public, key.sign(b"other" + raw)).integrity_valid


def test_altered_signature(signed):
    _, public, raw, sig = signed
    assert not verify_seal(raw, b"document", public, bytes([sig[0] ^ 1]) + sig[1:]).integrity_valid


def test_limits(signed):
    _, public, raw, sig = signed
    for args in ((raw, b"x" * (MAX_ARTIFACT + 1), public, sig), (raw, b"document", b"x", sig),
                 (raw, b"document", public, b"x")):
        with pytest.raises(ValueError):
            verify_seal(*args)


def test_missing_provider_fails_closed(monkeypatch):
    real_import = builtins.__import__

    def blocked(name, *args, **kwargs):
        if name.startswith("cryptography"):
            raise ImportError("blocked")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked)
    with pytest.raises(VerificationUnavailable):
        verify_seal(canonical_manifest(fields()), b"document", b"x" * 32, b"x" * 64)


@pytest.mark.parametrize("field,expected_artifact,expected_fingerprint", [
    ("sha256", False, True),
    ("key_sha256", True, False),
])
def test_valid_signature_does_not_override_digest_checks(signed, field, expected_artifact, expected_fingerprint):
    key, public, raw, _ = signed
    altered = canonical_manifest(parse_manifest(raw) | {field: "0" * 64})
    result = verify_seal(altered, b"document", public, key.sign(DOMAIN + altered))
    assert result.signature_valid
    assert result.artifact_matches is expected_artifact
    assert result.fingerprint_matches is expected_fingerprint
    assert not result.integrity_valid
    assert result.trust == "not_evaluated"
