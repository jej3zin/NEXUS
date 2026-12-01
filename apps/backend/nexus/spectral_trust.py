"""Evaluate an operator-supplied public trust snapshot; no trust enrollment or key custody."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Literal
from uuid import UUID

from nexus.spectral_seal import SealVerification, parse_manifest, verify_seal

MAX_BINDINGS = 1000


def _utc(value: datetime) -> datetime:
    if type(value) is not datetime or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class PublicBinding:
    key_sha256: str
    instance_id: str
    revoked: bool = False

    def __post_init__(self):
        if type(self.key_sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", self.key_sha256):
            raise ValueError("Invalid public key fingerprint")
        if type(self.instance_id) is not str or str(UUID(self.instance_id)) != self.instance_id:
            raise ValueError("Invalid instance identity")
        if type(self.revoked) is not bool:
            raise ValueError("Invalid revocation state")


@dataclass(frozen=True)
class TrustSnapshot:
    """Must originate from a trusted local controller, never from a seal or its author."""
    observed_at: datetime
    bindings: tuple[PublicBinding, ...]

    def __post_init__(self):
        object.__setattr__(self, "observed_at", _utc(self.observed_at))
        if type(self.bindings) is not tuple or len(self.bindings) > MAX_BINDINGS:
            raise ValueError("Invalid trust snapshot size or type")
        if any(type(binding) is not PublicBinding for binding in self.bindings):
            raise ValueError("Invalid binding")
        if len({binding.key_sha256 for binding in self.bindings}) != len(self.bindings):
            raise ValueError("Duplicate public key fingerprint")


TrustState = Literal["invalid_integrity", "unknown_key", "identity_mismatch", "revoked", "stale", "trusted_locally"]


@dataclass(frozen=True)
class TrustEvaluation:
    verification: SealVerification
    state: TrustState
    snapshot_observed_at: datetime
    snapshot_fresh: bool


def verify_with_trust(manifest: bytes, artifact: bytes, public_key: bytes, signature: bytes,
                      snapshot: TrustSnapshot, *, now: datetime, max_age: timedelta) -> TrustEvaluation:
    """Read-only evaluation; a local trust match is not an authorization or proof of authorship."""
    if type(snapshot) is not TrustSnapshot or type(max_age) is not timedelta or max_age <= timedelta(0):
        raise ValueError("Invalid trust policy")
    instant = _utc(now)
    if snapshot.observed_at > instant:
        raise ValueError("Trust snapshot from the future")
    fresh = instant - snapshot.observed_at <= max_age
    verification = verify_seal(manifest, artifact, public_key, signature)
    state: TrustState = "invalid_integrity"
    if verification.integrity_valid:
        fields = parse_manifest(manifest)
        binding = next((b for b in snapshot.bindings if b.key_sha256 == fields["key_sha256"]), None)
        if binding is None:
            state = "unknown_key"
        elif binding.revoked:
            state = "revoked"
        elif binding.instance_id != fields["instance_id"]:
            state = "identity_mismatch"
        elif not fresh:
            state = "stale"
        else:
            state = "trusted_locally"
    return TrustEvaluation(verification, state, snapshot.observed_at, fresh)
