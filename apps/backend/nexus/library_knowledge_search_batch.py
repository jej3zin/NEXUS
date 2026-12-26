"""Atomic digest-only lexical search over an explicit bounded source selection.

All jobs share one trusted private ledger. Each source needs its own existing
search and eligibility grants, plus independent approval of the full selection.
No partial result on error; no discovery, snippets, memory, or persistent index.
"""
from dataclasses import dataclass, field
from time import monotonic

from . import library_knowledge_classification as classes
from . import library_knowledge_progress as ledger
from . import library_knowledge_reader as reader
from . import library_knowledge_reference as reference
from . import library_knowledge_search as search
from .guardian import Decision
from .library_knowledge_preview import SourceClaim, Preview, MAX_BYTES, _digest
from .library_quarantine_worker import worker_lease

SEARCH = "library.knowledge.search.batch"
APPROVE = "library.knowledge.search.batch.approve"
_ACTIONS = (SEARCH, *search._ACTIONS)
MAX_SOURCES = 4
MAX_SOURCE_BYTES = MAX_SOURCES * MAX_BYTES
TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class Source:
    scope: reader.Scope = field(repr=False)
    claim: SourceClaim = field(repr=False)
    candidate: Preview = field(repr=False)
    decisions: tuple[classes.ClassDecision, ...] = field(repr=False)
    expected_job_sha256: str


@dataclass(frozen=True)
class Grant:
    job_sha256: str
    search_approval: str = field(repr=False)
    source_approval: str = field(repr=False)


@dataclass(frozen=True)
class SourceSummary:
    job_sha256: str
    source_sha256: str
    preview_sha256: str
    classification_sha256: str
    terminal_checkpoint_sha256: str
    eligible_occurrences: int
    total_matches: int


@dataclass(frozen=True)
class RankedHit:
    job_sha256: str
    hit: search.Hit


@dataclass(frozen=True)
class BatchResult:
    selection_sha256: str
    purpose: classes.ReferencePurpose
    sources: tuple[SourceSummary, ...]
    hits: tuple[RankedHit, ...]
    total_matches: int
    eligible_occurrences: int
    algorithm: str = field(default="lexical-nfkc-casefold-v1", init=False)
    review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def _plan(sources, purpose, query, limit):
    if type(sources) is not tuple or not 1 <= len(sources) <= MAX_SOURCES:
        raise ValueError("Explicit bounded source selection required")
    search._terms(query, limit)
    seen_jobs, seen_paths = set(), set()
    jobs = []
    total = 0
    for source in sources:
        if type(source) is not Source:
            raise ValueError("Exact search source required")
        job = ledger._expected(source.scope, source.claim, source.candidate,
                               source.decisions, source.expected_job_sha256)
        path = (source.claim.volume_uuid, source.claim.entry.path)
        if job.identity in seen_jobs or path in seen_paths:
            raise ValueError("Duplicate source or job selection")
        seen_jobs.add(job.identity)
        seen_paths.add(path)
        total += source.claim.entry.size
        intent, selected, terms, terminal = search._intent(
            job, source.candidate, purpose, query, limit)
        jobs.append((source, job, intent, selected, terms, terminal))
    if total > MAX_SOURCE_BYTES:
        raise ValueError("Combined source byte limit exceeded")
    jobs.sort(key=lambda item: item[1].identity)
    digest = ledger._hash(["library-knowledge-search-batch-v1",
                           [item[2] for item in jobs]])
    return digest, tuple(jobs)


def approval_scope(sources, *, purpose, query, limit):
    """Pure selection intent. Input order does not change identical scope."""
    digest, _ = _plan(sources, purpose, query, limit)
    return "library.knowledge.search.batch.v1:" + digest


def _grants(grants, jobs):
    if type(grants) is not tuple or len(grants) != len(jobs):
        raise PermissionError("One exact grant pair per selected source required")
    mapped = {}
    used = set()
    for grant in grants:
        if type(grant) is not Grant:
            raise PermissionError("Invalid search grant pair")
        ident = _digest(grant.job_sha256)
        if ident in mapped:
            raise PermissionError("Repeated grant identity")
        for token in (grant.search_approval, grant.source_approval):
            if type(token) is not str or not 1 <= len(token) <= 256 or token in used:
                raise PermissionError("Independent one-use search and source grants required")
            used.add(token)
        mapped[ident] = grant
    if set(mapped) != {item[1].identity for item in jobs}:
        raise PermissionError("Grant selection changed")
    return mapped, used


def _policy(guardian):
    if any(guardian.policy.evaluate(action) != Decision.APPROVAL_REQUIRED
           for action in (APPROVE, search.APPROVE, reader.ELIGIBILITY, classes.REVIEW)):
        raise PermissionError("Explicit batch, search and source approval policy required")


def guarded_search(guardian, db, directory_fd, sources, *, purpose, query, limit,
                   approval, grants, cancelled):
    """Rank selected complete jobs under one lease and one publication boundary.

    The observation of each source is independently validated, not a promise of
    simultaneous filesystem state. Any failure denies the entire search result;
    consumed grants remain spent. No automatic retry or reference authority.
    """
    deadline = monotonic() + TIMEOUT_SECONDS

    def expired():
        return cancelled() or monotonic() >= deadline

    epoch, stop, check = ledger._checks(guardian, _ACTIONS, expired)
    digest, jobs = _plan(sources, purpose, query, limit)
    mapped, used = _grants(grants, jobs)
    if type(approval) is not str or not 1 <= len(approval) <= 256 or approval in used:
        raise PermissionError("Independent exact batch approval required")
    check()
    with worker_lease(directory_fd) as owned:
        ledger._durable(db)
        identity = ledger._file_identity(db, owned)
        progress = {}
        with ledger._transaction(db, write=False):
            for _, job, _, _, _, terminal in jobs:
                current = ledger._load(db, job, check)
                if current.completed != current.total or current.checkpoint_sha256[-1] != terminal:
                    raise PermissionError("Selected knowledge provenance incomplete")
                progress[job.identity] = current

        # Authorize the entire selection and each exact per-source search
        # before reading any payload. Eligibility is consumed by the pinned
        # reader independently for each respective source.
        with guardian.lock:
            check()
            _policy(guardian)
            guardian.require(APPROVE, scope="library.knowledge.search.batch.v1:" + digest,
                             approval=approval)
            for _, job, intent, _, _, _ in jobs:
                check()
                guardian.require(search.APPROVE, scope=intent,
                                 approval=mapped[job.identity].search_approval)
            check()

        summaries, hits = [], []
        for source, job, _, selected, terms, terminal in jobs:
            check()
            actual, records = reference._canonical_records(
                guardian, source.scope, source.claim, source.candidate,
                mapped[job.identity].source_approval, stop, check)
            ranked = search._rank(records, selected, progress[job.identity], terms, check)
            summaries.append(SourceSummary(job.identity, actual.source_sha256, actual.identity,
                job.plan.identity, terminal, len(selected), len(ranked)))
            hits.extend(RankedHit(job.identity, hit) for hit in ranked[:limit])
            del records
        hits.sort(key=lambda item: (-item.hit.score, item.job_sha256, item.hit.ordinal))
        result = BatchResult(digest, purpose, tuple(summaries), tuple(hits[:limit]),
                             sum(item.total_matches for item in summaries),
                             sum(item.eligible_occurrences for item in summaries))
        with guardian.authorized_publication(epoch, _ACTIONS), ledger._transaction(db, write=False):
            ledger._recheck(db, owned, identity)
            _policy(guardian)
            for _, job, _, _, _, _ in jobs:
                if ledger._load(db, job, check) != progress[job.identity]:
                    raise ValueError("Selected search provenance changed")
            check()
            return result
