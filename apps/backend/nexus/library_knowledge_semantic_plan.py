"""Dormant exact semantic search intent; no inference, storage or authority.

Reuses the existing source selection and embedding configuration contracts.
The result is a proposal only; a later guarded executor must independently
revalidate provenance, consume grants, and enforce local provider isolation.
"""
from dataclasses import dataclass, field

from . import knowledge_embedding_settings as embeddings
from . import library_knowledge_progress as ledger
from . import library_knowledge_search_batch as batch
from .library_knowledge_classification import EvidenceClass, ReferencePurpose

MAX_OCCURRENCES = 16
MAX_DIMENSIONS = 2048
ALGORITHM = "cosine-exact-v1"


@dataclass(frozen=True)
class EmbeddingProfile:
    provider: str
    model: str
    digest: str
    context_tokens: int
    dimensions: int

    def __post_init__(self):
        profile = embeddings.normalize(dict(provider=self.provider, model=self.model,
                                            digest=self.digest, context_tokens=self.context_tokens))
        if profile["digest"] != self.digest:
            raise ValueError("Canonical embedding digest required")
        if type(self.dimensions) is not int or not 1 <= self.dimensions <= MAX_DIMENSIONS:
            raise ValueError("Invalid embedding dimensions")


@dataclass(frozen=True)
class Occurrence:
    job_sha256: str
    ordinal: int
    record_sha256: str
    checkpoint_sha256: str
    evidence_class: EvidenceClass


@dataclass(frozen=True)
class SemanticPlan:
    identity: str
    selection_sha256: str
    profile: EmbeddingProfile
    purpose: ReferencePurpose
    limit: int
    occurrences: tuple[Occurrence, ...]
    algorithm: str = field(default=ALGORITHM, init=False)
    review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def plan(sources, *, purpose, query, limit, profile):
    """Bound exact ordered occurrences, query and model; never read payloads.

    Even an exact digest is not proof that a model or source has been verified.
    Do not truncate an oversized selection or silently mix evidence classes.
    """
    if type(profile) is not EmbeddingProfile:
        raise ValueError("Explicit embedding profile required")
    profile.__post_init__()
    selection, jobs = batch._plan(sources, purpose, query, limit)
    count = sum(len(selected) for _, _, _, selected, _, _ in jobs)
    if not 1 <= count <= MAX_OCCURRENCES:
        raise ValueError("Semantic occurrence budget exceeded or empty")
    occurrences = []
    for _, job, _, selected, _, _ in jobs:
        chosen = {item.ordinal for item in selected}
        previous = job.identity
        for item in job.plan.decisions:
            previous = ledger._checkpoint_digest(job, previous, item)
            if item.ordinal in chosen:
                occurrences.append(Occurrence(job.identity, item.ordinal,
                    item.record_sha256, previous, item.evidence_class))
    exact = tuple(occurrences)
    identity = ledger._hash(["library-knowledge-semantic-plan-v1", selection,
        [profile.provider, profile.model, profile.digest, profile.context_tokens,
         profile.dimensions], ALGORITHM, purpose.value, limit,
        [[x.job_sha256, x.ordinal, x.record_sha256, x.checkpoint_sha256,
          x.evidence_class.value] for x in exact]])
    return SemanticPlan(identity, selection, profile, purpose, limit, exact)
