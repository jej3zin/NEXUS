"""Offline verification of a v1 Selo de Origem; no key custody or trust grants."""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import hmac
import json
import re
from uuid import UUID

DOMAIN = b"NEXUS/Selo-de-Origem/v1\x00"
MAX_MANIFEST = 4096
MAX_ARTIFACT = 16 * 1024 * 1024
FIELDS = {"schema", "instance_id", "generation", "version", "created_at", "sha256", "key_sha256"}


class VerificationUnavailable(RuntimeError):
    """The reviewed Ed25519 provider is unavailable."""


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate manifest field")
        result[key] = value
    return result


def canonical_manifest(fields: dict) -> bytes:
    if type(fields) is not dict or set(fields) != FIELDS:
        raise ValueError("Unknown or missing manifest fields")
    if any(type(value) is not str for value in fields.values()):
        raise ValueError("Manifest values must be strings")
    if fields["schema"] != "nexus.seal.v1":
        raise ValueError("Unsupported seal schema")
    if str(UUID(fields["instance_id"])) != fields["instance_id"]:
        raise ValueError("Noncanonical instance identity")
    if not re.fullmatch(r"NX-(?:00[1-9]|0[1-9][0-9]|[1-9][0-9]{2,8})", fields["generation"]):
        raise ValueError("Invalid generation")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+-]{0,63}", fields["version"]):
        raise ValueError("Invalid version")
    stamp = fields["created_at"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp):
        raise ValueError("Invalid declared UTC timestamp")
    datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    for name in ("sha256", "key_sha256"):
        if not re.fullmatch(r"[0-9a-f]{64}", fields[name]):
            raise ValueError("Invalid SHA-256 digest")
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def parse_manifest(raw: bytes) -> dict:
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_MANIFEST:
        raise ValueError("Invalid manifest size or type")
    try:
        fields = json.loads(raw.decode("ascii"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, RecursionError, ValueError) as error:
        raise ValueError("Invalid manifest JSON") from error
    if canonical_manifest(fields) != raw:
        raise ValueError("Manifest is not canonical")
    return fields


@dataclass(frozen=True)
class SealVerification:
    signature_valid: bool
    artifact_matches: bool
    fingerprint_matches: bool

    @property
    def integrity_valid(self) -> bool:
        return self.signature_valid and self.artifact_matches and self.fingerprint_matches

    @property
    def trust(self) -> str:
        # Key ownership, revocation and authorization are not evaluated here.
        return "not_evaluated"


def verify_seal(manifest: bytes, artifact: bytes, public_key: bytes, signature: bytes) -> SealVerification:
    fields = parse_manifest(manifest)
    if type(artifact) is not bytes or len(artifact) > MAX_ARTIFACT:
        raise ValueError("Invalid artifact size or type")
    if type(public_key) is not bytes or len(public_key) != 32:
        raise ValueError("Invalid Ed25519 public key")
    if type(signature) is not bytes or len(signature) != 64:
        raise ValueError("Invalid Ed25519 signature length")
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as error:
        raise VerificationUnavailable("Ed25519 provider unavailable") from error
    valid = False
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, DOMAIN + manifest)
        valid = True
    except InvalidSignature:
        pass
    except UnsupportedAlgorithm as error:
        raise VerificationUnavailable("Ed25519 provider unavailable") from error
    return SealVerification(
        valid,
        hmac.compare_digest(sha256(artifact).hexdigest(), fields["sha256"]),
        hmac.compare_digest(sha256(public_key).hexdigest(), fields["key_sha256"]),
    )
