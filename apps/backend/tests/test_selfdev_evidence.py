from hashlib import sha256

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.self_development import CHECKS
from nexus.selfdev_evidence import MAX_ARTIFACT_BYTES, REVIEW_ACTION, inspect_evidence


@pytest.fixture
def case(tmp_path):
    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(
        allowed=frozenset({REVIEW_ACTION, "guardian.stop", "guardian.resume"})
    ))
    proposal = {"digest": "a" * 64, "payload": {"candidate_sha": "b" * 40}}
    artifacts = {name: name.encode() for name in CHECKS}
    manifest = {
        "proposal_digest": proposal["digest"],
        "candidate_sha": proposal["payload"]["candidate_sha"],
        "checks": {name: {"sha256": sha256(data).hexdigest(), "passed": True}
                   for name, data in artifacts.items()},
    }
    return guardian, proposal, manifest, artifacts


def test_matching_bytes_are_not_approval(case):
    result = inspect_evidence(*case)
    assert result["all_digests_match"]
    assert result["all_declared_passed"]
    assert result["independent_result_verified"] is False
    assert "approval" not in result


def test_tampered_bytes(case):
    guardian, proposal, manifest, artifacts = case
    artifacts["unit"] = b"modified"
    result = inspect_evidence(guardian, proposal, manifest, artifacts)
    assert not result["all_digests_match"]
    assert not result["checks"]["unit"]["digest_matches"]


def test_failed_check_not_hidden(case):
    guardian, proposal, manifest, artifacts = case
    manifest["checks"]["unit"]["passed"] = False
    result = inspect_evidence(guardian, proposal, manifest, artifacts)
    assert result["all_digests_match"]
    assert not result["all_declared_passed"]


@pytest.mark.parametrize("key", ["proposal_digest", "candidate_sha"])
def test_cross_candidate_evidence_rejected(case, key):
    guardian, proposal, manifest, artifacts = case
    manifest[key] = "c" * 64
    with pytest.raises(ValueError, match="different"):
        inspect_evidence(guardian, proposal, manifest, artifacts)


@pytest.mark.parametrize("value", [b"", b"x" * (MAX_ARTIFACT_BYTES + 1), bytearray(b"x"), "path"])
def test_artifact_limits(case, value):
    guardian, proposal, manifest, artifacts = case
    artifacts["unit"] = value
    with pytest.raises(ValueError, match="bounded"):
        inspect_evidence(guardian, proposal, manifest, artifacts)


def test_missing_check(case):
    guardian, proposal, manifest, artifacts = case
    del manifest["checks"]["unit"]
    with pytest.raises(ValueError, match="categories"):
        inspect_evidence(guardian, proposal, manifest, artifacts)


def test_integer_is_not_boolean(case):
    guardian, proposal, manifest, artifacts = case
    manifest["checks"]["unit"]["passed"] = 1
    with pytest.raises(ValueError, match="declared"):
        inspect_evidence(guardian, proposal, manifest, artifacts)


def test_default_deny(case, tmp_path):
    _, proposal, manifest, artifacts = case
    guardian = RuntimeGuardian(tmp_path / "denied.db", Policy())
    with pytest.raises(PermissionError):
        inspect_evidence(guardian, proposal, manifest, artifacts)


def test_stop_and_resume(case):
    guardian, proposal, manifest, artifacts = case
    guardian.set_stopped(True)
    with pytest.raises(PermissionError):
        inspect_evidence(guardian, proposal, manifest, artifacts)
    guardian.set_stopped(False)
    assert inspect_evidence(guardian, proposal, manifest, artifacts)["all_digests_match"]
