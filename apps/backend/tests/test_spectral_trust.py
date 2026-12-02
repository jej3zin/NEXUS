from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest

from nexus.spectral_seal import DOMAIN, canonical_manifest
from nexus.spectral_trust import MAX_BINDINGS, PublicBinding, TrustSnapshot, verify_with_trust

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)
AGE = timedelta(hours=1)
INSTANCE = "12345678-1234-4234-8234-123456789abc"
OTHER = "12345678-1234-4234-8234-123456789abd"


@pytest.fixture
def seal():
    ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    private = ed.Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes_raw()
    fingerprint = sha256(public).hexdigest()
    manifest = canonical_manifest({
        "schema": "nexus.seal.v1", "instance_id": INSTANCE, "generation": "NX-001",
        "version": "1.0.0", "created_at": "2026-11-30T00:00:00Z",
        "sha256": sha256(b"data").hexdigest(), "key_sha256": fingerprint,
    })
    return (manifest, b"data", public, private.sign(DOMAIN + manifest)), fingerprint


@pytest.mark.parametrize("age,kind,expected,fresh", [
    (0, "match", "trusted_locally", True),
    (3600, "match", "trusted_locally", True),
    (3601, "match", "stale", False),
    (0, "missing", "unknown_key", True),
    (3601, "missing", "unknown_key", False),
    (0, "other", "identity_mismatch", True),
    (0, "revoked", "revoked", True),
    (3601, "revoked", "revoked", False),
])
def test_trust_states(seal, age, kind, expected, fresh):
    args, fingerprint = seal
    entries = () if kind == "missing" else (
        PublicBinding(fingerprint, OTHER if kind == "other" else INSTANCE, kind == "revoked"),
    )
    snapshot = TrustSnapshot(NOW - timedelta(seconds=age), entries)
    result = verify_with_trust(*args, snapshot, now=NOW, max_age=AGE)
    assert result.state == expected and result.snapshot_fresh is fresh
    assert result.verification.integrity_valid
    assert result.verification.trust == "not_evaluated"


def test_integrity_failure_not_trusted(seal):
    (manifest, _, key, sig), fingerprint = seal
    snapshot = TrustSnapshot(NOW, (PublicBinding(fingerprint, INSTANCE),))
    result = verify_with_trust(manifest, b"changed", key, sig, snapshot, now=NOW, max_age=AGE)
    assert result.state == "invalid_integrity"


@pytest.mark.parametrize("fingerprint,instance,revoked", [
    ("bad", INSTANCE, False), ("A" * 64, INSTANCE, False),
    ("0" * 64, "bad", False), ("0" * 64, INSTANCE, 1),
])
def test_invalid_binding(fingerprint, instance, revoked):
    with pytest.raises(ValueError):
        PublicBinding(fingerprint, instance, revoked)


def test_invalid_snapshot():
    binding = PublicBinding("0" * 64, INSTANCE)
    for observed, entries in ((NOW.replace(tzinfo=None), ()), (NOW, [binding]),
                              (NOW, (binding, binding)), (NOW, (object(),)),
                              (NOW, (binding,) * (MAX_BINDINGS + 1))):
        with pytest.raises(ValueError):
            TrustSnapshot(observed, entries)


@pytest.mark.parametrize("when,max_age", [
    (NOW - timedelta(seconds=1), AGE), (NOW.replace(tzinfo=None), AGE),
    (NOW, timedelta(0)), (NOW, timedelta(seconds=-1)), (NOW, 3600),
])
def test_invalid_policy(seal, when, max_age):
    args, _ = seal
    with pytest.raises(ValueError):
        verify_with_trust(*args, TrustSnapshot(NOW, ()), now=when, max_age=max_age)
