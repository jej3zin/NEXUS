"""Fail-closed policy for local update candidates; no execution or network I/O."""
from dataclasses import dataclass
from enum import Enum
import re


class UpdateMode(str, Enum):
    DISABLED = "disabled"
    MANUAL = "manual"
    SUPERVISED = "supervised"
    AUTONOMOUS = "autonomous"


REQUIRED_CHECKS = frozenset({
    "review", "security", "backend", "frontend", "rust", "release",
    "native_smoke", "backup", "rollback_ready",
})


@dataclass(frozen=True)
class Candidate:
    base_sha: str
    head_sha: str

    def __post_init__(self):
        for sha in (self.base_sha, self.head_sha):
            if not re.fullmatch(r"[0-9a-f]{40}", sha):
                raise ValueError("Full Git commit SHA required")
        if self.base_sha == self.head_sha:
            raise ValueError("Candidate must differ from base")


@dataclass(frozen=True)
class Evidence:
    candidate: Candidate
    passed_checks: frozenset[str]


def integration_eligible(
    candidate: Candidate, evidence: Evidence, *,
    current_base: str, mode: UpdateMode = UpdateMode.SUPERVISED,
    guardian_allowed: bool = False, approved: Candidate | None = None,
) -> bool:
    """Pure eligibility check, not an authorization token or execution boundary."""
    if mode not in (UpdateMode.MANUAL, UpdateMode.SUPERVISED):
        # Autonomous integration is intentionally unavailable in this foundation.
        return False
    return (
        guardian_allowed is True
        and approved == candidate
        and evidence.candidate == candidate
        and current_base == candidate.base_sha
        and REQUIRED_CHECKS <= evidence.passed_checks
    )
