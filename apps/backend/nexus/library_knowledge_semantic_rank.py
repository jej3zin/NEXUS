"""Pure synthetic semantic vector evidence and bounded cosine ranking.

No model call, source read, approval, persistence or publication. A request
or vector digest binds a claim, not the authenticity of inference. A future
trusted executor must verify artifacts and exact inputs independently.
"""
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
from math import fsum, isfinite
from struct import pack
from time import monotonic

from .knowledge_chunks import _vector
from .knowledge_stage import MAX_BATCH_RECORDS
from .library_knowledge_preview import _digest
from . import library_knowledge_progress as ledger
from . import library_knowledge_semantic_plan as semantic

RANK_SECONDS = 5
MAX_VALUE = 1e100


@dataclass(frozen=True)
class EmbeddingRequest:
    identity: str
    plan_sha256: str
    profile: semantic.EmbeddingProfile
    input_sha256: str
    occurrence: semantic.Occurrence | None  # None is the exact query.


@dataclass(frozen=True)
class VectorEvidence:
    request: EmbeddingRequest
    vector_sha256: str
    values: tuple[float, ...] = field(repr=False)


@dataclass(frozen=True)
class Hit:
    occurrence: semantic.Occurrence
    vector_sha256: str
    score: float


@dataclass(frozen=True)
class Ranking:
    plan_sha256: str
    evidence_sha256: str
    purpose: semantic.ReferencePurpose
    hits: tuple[Hit, ...]
    eligible_occurrences: int
    algorithm: str = field(default=semantic.ALGORITHM, init=False)
    review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    inference_verified: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def _request(plan_sha256, profile, input_sha256, occurrence):
    _digest(plan_sha256)
    _digest(input_sha256)
    if type(profile) is not semantic.EmbeddingProfile:
        raise ValueError("Exact embedding profile required")
    profile.__post_init__()
    if occurrence is None:
        binding = ["query"]
    else:
        if type(occurrence) is not semantic.Occurrence:
            raise ValueError("Exact occurrence required")
        for digest in (occurrence.job_sha256, occurrence.record_sha256, occurrence.checkpoint_sha256):
            _digest(digest)
        if (type(occurrence.ordinal) is not int or not 1 <= occurrence.ordinal <= MAX_BATCH_RECORDS
                or type(occurrence.evidence_class) is not semantic.EvidenceClass
                or occurrence.record_sha256 != input_sha256):
            raise ValueError("Embedding occurrence identity mismatch")
        binding = ["record", occurrence.job_sha256, occurrence.ordinal,
                   occurrence.record_sha256, occurrence.checkpoint_sha256,
                   occurrence.evidence_class.value]
    identity = ledger._hash(["library-semantic-embedding-request-v1", plan_sha256,
        [profile.provider, profile.model, profile.digest, profile.context_tokens, profile.dimensions],
        input_sha256, binding])
    return EmbeddingRequest(identity, plan_sha256, profile, input_sha256, occurrence)


def requests(sources, *, purpose, query, limit, profile, expected_plan_sha256):
    """Re-derive every request from the exact R1 intent, not a caller plan object."""
    planned = semantic.plan(sources, purpose=purpose, query=query, limit=limit, profile=profile)
    if not compare_digest(planned.identity, _digest(expected_plan_sha256)):
        raise ValueError("Semantic plan changed")
    query_request = _request(planned.identity, profile, sha256(query.encode("utf-8")).hexdigest(), None)
    return (query_request,) + tuple(_request(planned.identity, profile, item.record_sha256, item)
                                    for item in planned.occurrences)


def _checked_vector(values, dimensions):
    if type(values) is not tuple or len(values) != dimensions:
        raise ValueError("Exact bounded vector tuple required")
    if any(type(value) not in (int, float) or abs(value) > MAX_VALUE or not isfinite(value)
           for value in values):
        raise ValueError("Invalid embedding value")
    raw = tuple(float(value) for value in values)
    scale = max(map(abs, raw))
    if not scale:
        raise ValueError("Zero embedding")
    # Scale first so even subnormal finite vectors normalize correctly. Reuse
    # the canonical vector normalizer rather than introduce a different metric.
    unit = _vector([value / scale for value in raw], dimensions)
    digest = sha256(pack(f">{dimensions}d", *raw)).hexdigest()
    return raw, unit, digest


def capture(request, values):
    """Bind a supplied vector claim to its request and canonical binary64 bytes."""
    if type(request) is not EmbeddingRequest or request != _request(
            request.plan_sha256, request.profile, request.input_sha256, request.occurrence):
        raise ValueError("Invalid embedding request")
    raw, _, digest = _checked_vector(values, request.profile.dimensions)
    return VectorEvidence(request, digest, raw)


def rank(sources, *, purpose, query, limit, profile, expected_plan_sha256, evidence, cancelled):
    """Rank the complete exact selection or return nothing on error/cancellation.

    Scores are signed cosine similarity, not confidence or factual verification.
    Hashes detect changed claims; recomputing a forged claim cannot prove inference.
    """
    deadline = monotonic() + RANK_SECONDS

    def check():
        if cancelled():
            raise InterruptedError("Semantic ranking cancelled")
        if monotonic() >= deadline:
            raise TimeoutError("Semantic ranking deadline exceeded")

    check()
    expected = requests(sources, purpose=purpose, query=query, limit=limit, profile=profile,
                        expected_plan_sha256=expected_plan_sha256)
    if type(evidence) is not tuple or len(evidence) != len(expected):
        raise ValueError("Complete exact vector evidence required")
    wanted = {item.identity: item for item in expected}
    verified = {}
    for item in evidence:
        check()
        if type(item) is not VectorEvidence or type(item.request) is not EmbeddingRequest:
            raise ValueError("Exact vector evidence required")
        key = _digest(item.request.identity)
        if (key in verified or key not in wanted or item.request != wanted[key]
                or item.request != _request(item.request.plan_sha256, item.request.profile,
                                            item.request.input_sha256, item.request.occurrence)):
            raise ValueError("Duplicate, stale or mismatched vector request")
        _, unit, digest = _checked_vector(item.values, profile.dimensions)
        if not compare_digest(digest, _digest(item.vector_sha256)):
            raise ValueError("Vector bytes changed")
        verified[key] = (unit, digest)
    q, _ = verified[expected[0].identity]
    hits = []
    for request in expected[1:]:
        check()
        unit, digest = verified[request.identity]
        score = max(-1.0, min(1.0, fsum(a*b for a, b in zip(q, unit))))
        hits.append(Hit(request.occurrence, digest, score))
    hits.sort(key=lambda hit: (-hit.score, hit.occurrence.job_sha256, hit.occurrence.ordinal))
    identity = ledger._hash(["library-semantic-vector-evidence-v1", expected_plan_sha256,
                             [[request.identity, verified[request.identity][1]] for request in expected]])
    check()
    return Ranking(expected_plan_sha256, identity, purpose, tuple(hits[:limit]), len(hits))
