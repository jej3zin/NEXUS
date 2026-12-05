"""Trusted in-process authorization adapter; not an HTTP or CLI grant issuer."""
from nexus.guardian import RuntimeGuardian
from nexus.local_update_policy import Candidate

ACTION = "local_update.validate"
CONSUMER = "local_update.validate"


def scope(candidate: Candidate) -> str:
    return f"{candidate.base_sha}:{candidate.head_sha}"


def require_validation(guardian: RuntimeGuardian, candidate: Candidate,
                       approval: str) -> None:
    if not approval:
        raise PermissionError(ACTION)
    guardian.require(ACTION, scope=scope(candidate), approval=approval, consumer=CONSUMER)


def require_running(guardian: RuntimeGuardian) -> None:
    # A failed state read must propagate and prevent further work.
    if guardian.status()["stopped"]:
        raise PermissionError("Guardian stopped")
