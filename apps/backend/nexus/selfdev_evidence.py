"""Read-only evidence verification for a human maintenance controller.

No filesystem reads, process execution, network, approvals, or deployment.
A matching digest proves byte integrity, not the truth of a test report.
"""
from hashlib import sha256
from hmac import compare_digest
import re

from nexus.self_development import CHECKS

MAX_ARTIFACT_BYTES = 1024 * 1024
REVIEW_ACTION = "selfdev.evidence.inspect"
_HEX = re.compile(r"[0-9a-f]{64}")


def inspect_evidence(guardian, proposal, manifest, artifacts):
    """Return digest matches for the exact proposal, never a permission grant.

    The caller must be a trusted human-operated controller. The Guardian
    policy must explicitly allow inspection; no approval token is accepted.
    The manifest must come from an independently trusted source to be useful.
    """
    guardian.require(REVIEW_ACTION)
    if not isinstance(manifest, dict) or set(manifest) != {
        "proposal_digest", "candidate_sha", "checks"
    }:
        raise ValueError("Invalid evidence manifest")
    if (manifest["proposal_digest"] != proposal["digest"]
            or manifest["candidate_sha"] != proposal["payload"]["candidate_sha"]):
        raise ValueError("Evidence belongs to a different proposal or candidate")
    checks = manifest["checks"]
    if not isinstance(checks, dict) or set(checks) != CHECKS:
        raise ValueError("All evidence categories required")
    if not isinstance(artifacts, dict) or set(artifacts) != CHECKS:
        raise ValueError("All artifact bytes required")

    matches = {}
    for category in sorted(CHECKS):
        entry = checks[category]
        if not isinstance(entry, dict) or set(entry) != {"sha256", "passed"}:
            raise ValueError("Invalid evidence entry")
        digest = entry["sha256"]
        if not isinstance(digest, str) or not _HEX.fullmatch(digest):
            raise ValueError("Invalid artifact digest")
        if type(entry["passed"]) is not bool:
            raise ValueError("Invalid declared result")
        data = artifacts[category]
        if type(data) is not bytes or not 0 < len(data) <= MAX_ARTIFACT_BYTES:
            raise ValueError("Artifact must contain bounded immutable bytes")
        matches[category] = {
            "digest_matches": compare_digest(sha256(data).hexdigest(), digest),
            "declared_passed": entry["passed"],
        }

    guardian.require(REVIEW_ACTION)
    return {
        "proposal_digest": proposal["digest"],
        "candidate_sha": proposal["payload"]["candidate_sha"],
        "checks": matches,
        "all_digests_match": all(item["digest_matches"] for item in matches.values()),
        "all_declared_passed": all(item["declared_passed"] for item in matches.values()),
        "independent_result_verified": False,
    }
