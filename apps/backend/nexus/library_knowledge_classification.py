"""Dormant per-occurrence classification contract; never a truth verdict."""
from dataclasses import dataclass, field
from enum import Enum
from hashlib import sha256
from hmac import compare_digest
import json

from .guardian import Decision
from .library_catalog_guardian import _authorize, _cancelled
from .library_knowledge_preview import Preview, _digest
from .knowledge_stage import MAX_BATCH_RECORDS

CLASSIFY = "library.knowledge.classification.prepare"
REVIEW = "library.knowledge.classification.review.approve"
_ACTIONS = (CLASSIFY,)


class EvidenceClass(str, Enum):
    FACT_CLAIM = "fact_claim"
    HYPOTHESIS = "hypothesis"
    OPINION = "opinion"
    FICTION = "fiction"
    UNKNOWN = "unknown"


class ReferencePurpose(str, Enum):
    FACT_CLAIMS = "fact_claims"
    HYPOTHESES = "hypotheses"
    OPINIONS = "opinions"
    FICTION = "fiction"
    UNKNOWN = "unknown"
    VERIFIED_FACTS = "verified_facts"


_PURPOSE = {
    ReferencePurpose.FACT_CLAIMS: EvidenceClass.FACT_CLAIM,
    ReferencePurpose.HYPOTHESES: EvidenceClass.HYPOTHESIS,
    ReferencePurpose.OPINIONS: EvidenceClass.OPINION,
    ReferencePurpose.FICTION: EvidenceClass.FICTION,
    ReferencePurpose.UNKNOWN: EvidenceClass.UNKNOWN,
}


@dataclass(frozen=True)
class ClassDecision:
    ordinal: int
    record_sha256: str
    evidence_class: EvidenceClass

    def __post_init__(self):
        if type(self.ordinal) is not int or not 1 <= self.ordinal <= MAX_BATCH_RECORDS:
            raise ValueError("Invalid record ordinal")
        _digest(self.record_sha256)
        if type(self.evidence_class) is not EvidenceClass:
            raise ValueError("Explicit recognized evidence class required")


@dataclass(frozen=True)
class ClassificationPlan:
    identity: str
    preview_identity: str
    source_sha256: str
    batch_sha256: str
    decisions: tuple[ClassDecision, ...]
    review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def plan(candidate, decisions):
    """Bind every ordered occurrence to an explicit proposed classification.

    Content is never interpreted as a classification command. No inference,
    facts or approval derived from a document, hash, or caller's claim.
    """
    if type(candidate) is not Preview or candidate.review_required is not True or candidate.production_qualified is not False:
        raise ValueError("Expected experimental digest-only preview")
    for digest in (candidate.identity, candidate.source_sha256, candidate.batch_sha256):
        _digest(digest)
    if (type(candidate.record_sha256) is not tuple
            or not 1 <= len(candidate.record_sha256) <= MAX_BATCH_RECORDS
            or type(decisions) is not tuple
            or len(decisions) != len(candidate.record_sha256)):
        raise ValueError("Exact ordered classification coverage required")
    for ordinal, (digest, decision) in enumerate(zip(candidate.record_sha256, decisions), 1):
        _digest(digest)
        if type(decision) is not ClassDecision:
            raise ValueError("Expected classification decision")
        decision.__post_init__()
        if decision.ordinal != ordinal or not compare_digest(decision.record_sha256, digest):
            raise ValueError("Classification occurrence mismatch")
    payload = ["library-knowledge-classification-v1", candidate.identity,
               candidate.source_sha256, candidate.batch_sha256,
               [[d.ordinal, d.record_sha256, d.evidence_class.value] for d in decisions]]
    identity = sha256(json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()
    return ClassificationPlan(identity, candidate.identity, candidate.source_sha256,
                              candidate.batch_sha256, decisions)


def approval_scope(candidate, decisions):
    return "library.knowledge.classification.v1:" + plan(candidate, decisions).identity


@dataclass(frozen=True)
class ReviewReceipt:
    plan: ClassificationPlan
    classification_reviewed: bool = field(default=True, init=False)
    content_review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def guarded_review(guardian, candidate, decisions, *, expected_plan_sha256,
                   approval, cancelled):
    """Review exact labels only; not permission to stage or assert truth.

    The trusted caller must obtain the preview from the guarded source
    reader. The preview/receipt values are not bearer tokens or authenticity
    proof. Future persistence must revalidate the source and review.
    """
    if cancelled():
        raise InterruptedError("Classification review cancelled")
    proposed = plan(candidate, decisions)
    if not compare_digest(proposed.identity, _digest(expected_plan_sha256)):
        raise ValueError("Classification review intent changed")
    if type(approval) is not str or not 1 <= len(approval) <= 256:
        raise PermissionError("Independent classification approval required")
    with guardian.lock:
        epoch = _authorize(guardian, _ACTIONS)
        if guardian.policy.evaluate(REVIEW) != Decision.APPROVAL_REQUIRED:
            raise PermissionError("Explicit classification approval policy required")
        guardian.require(REVIEW, scope="library.knowledge.classification.v1:" + proposed.identity,
                         approval=approval)
        if guardian.epoch != epoch:
            raise PermissionError("Classification review revoked")
    with guardian.authorized_publication(epoch, _ACTIONS):
        if _cancelled(guardian, epoch, cancelled):
            raise InterruptedError("Classification review interrupted or revoked")
        if guardian.policy.evaluate(REVIEW) != Decision.APPROVAL_REQUIRED:
            raise PermissionError("Classification review policy changed")
        return ReviewReceipt(proposed)


def reference_candidates(candidate, decisions, *, purpose, expected_plan_sha256):
    """Pure, class-separated routing proposal, not active memory retrieval.

    All returned decisions are unverified, including FACT_CLAIM.
    VERIFIED_FACTS deliberately has no candidates at this stage.
    A future review/provenance gate must authorize retrieval independently.
    """
    if type(purpose) is not ReferencePurpose:
        raise ValueError("Explicit reference purpose required")
    proposed = plan(candidate, decisions)
    if not compare_digest(proposed.identity, _digest(expected_plan_sha256)):
        raise ValueError("Classification plan changed")
    if purpose is ReferencePurpose.VERIFIED_FACTS:
        return ()
    return tuple(d for d in proposed.decisions if d.evidence_class is _PURPOSE[purpose])
