"""Bounded local lexical discovery over one explicitly approved complete job.

Only digest-bound hits, no snippets, vector index, memory access, model, or
network. Opening a result requires independent exact reference authorization.
"""
from dataclasses import dataclass, field
import re
from time import monotonic
import unicodedata

from . import library_knowledge_classification as classes
from . import library_knowledge_progress as ledger
from . import library_knowledge_reader as reader
from . import library_knowledge_reference as reference
from .guardian import Decision
from .library_quarantine_worker import worker_lease

SEARCH = "library.knowledge.search"
APPROVE = "library.knowledge.search.approve"
_ACTIONS = (SEARCH, ledger.INSPECT, reader.READ, reader.PREVIEW)
MAX_QUERY_CHARS = 256
MAX_TERMS = 12
MAX_TERM_CHARS = 64
MAX_RESULTS = 10
RANK_SECONDS = 5
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class Hit:
    ordinal: int
    record_sha256: str
    checkpoint_sha256: str
    evidence_class: classes.EvidenceClass
    matched_terms: int
    score: int


@dataclass(frozen=True)
class SearchResult:
    job_sha256: str
    source_sha256: str
    preview_sha256: str
    classification_sha256: str
    terminal_checkpoint_sha256: str
    purpose: classes.ReferencePurpose
    hits: tuple[Hit, ...]
    total_matches: int
    eligible_occurrences: int
    algorithm: str = field(default="lexical-nfkc-casefold-v1", init=False)
    review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def _normalized(text):
    return unicodedata.normalize("NFKC", text).casefold()


def _terms(query, limit):
    if (type(query) is not str or not 1 <= len(query) <= MAX_QUERY_CHARS
            or any(unicodedata.category(ch)[0] == "C" for ch in query)):
        raise ValueError("Invalid bounded search query")
    if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
        raise ValueError("Invalid search limit")
    terms = tuple(sorted(set(_TOKEN.findall(_normalized(query)))))
    if not 1 <= len(terms) <= MAX_TERMS or any(len(t) > MAX_TERM_CHARS for t in terms):
        raise ValueError("Invalid search terms")
    return terms


def _intent(job, candidate, purpose, query, limit):
    terms = _terms(query, limit)
    if type(purpose) is not classes.ReferencePurpose:
        raise ValueError("Explicit search purpose required")
    if purpose is classes.ReferencePurpose.VERIFIED_FACTS:
        raise PermissionError("Verified fact search unavailable")
    selected = classes.reference_candidates(candidate, job.plan.decisions,
        purpose=purpose, expected_plan_sha256=job.plan.identity)
    previous = job.identity
    for item in job.plan.decisions:
        previous = ledger._checkpoint_digest(job, previous, item)
    # Raw query is not persisted or included in the audit scope; exact intent
    # binds even two differently spelled queries with equivalent matching terms.
    scope = "library.knowledge.search.v1:" + ledger._hash([
        job.identity, previous, purpose.value, query, limit, "lexical-nfkc-casefold-v1"])
    return scope, selected, terms, previous


def approval_scope(scope, claim, candidate, decisions, *, purpose, query, limit):
    """Pure exact-query approval intent, not a search grant."""
    job = ledger.plan(scope, claim, candidate, decisions)
    return _intent(job, candidate, purpose, query, limit)[0]


def _rank(records, decisions, progress, terms, check):
    deadline = monotonic() + RANK_SECONDS
    hits = []
    for decision in decisions:
        check()
        if monotonic() >= deadline:
            raise TimeoutError("Local ranking deadline exceeded")
        record = records[decision.ordinal-1]
        counts = dict.fromkeys(terms, 0)
        for token in _TOKEN.finditer(_normalized(record.content)):
            term = token.group()
            if term in counts and counts[term] < 3:
                counts[term] += 1
        coverage = sum(value > 0 for value in counts.values())
        if coverage:
            # Coverage dominates capped frequency. Stable ordinal tie break.
            score = coverage * (3 * MAX_TERMS + 1) + sum(counts.values())
            hits.append(Hit(decision.ordinal, record.digest,
                            progress.checkpoint_sha256[decision.ordinal-1],
                            decision.evidence_class, coverage, score))
    check()
    if monotonic() >= deadline:
        raise TimeoutError("Local ranking deadline exceeded")
    return tuple(sorted(hits, key=lambda hit: (-hit.score, hit.ordinal)))


def guarded_search(guardian, db, directory_fd, scope, claim, candidate, decisions, *,
                   expected_job_sha256, purpose, query, limit, approval, source_approval,
                   cancelled):
    """Require fresh exact search and source grants and a fully checked ledger.

    The controller selects the job and claim; no corpus-wide auto-discovery.
    Scores are lexical relevance only, not confidence or truth. Digest hits
    contain no record content and cannot authorize reference access.
    """
    epoch, stop, check = ledger._checks(guardian, _ACTIONS, cancelled)
    job = ledger._expected(scope, claim, candidate, decisions, expected_job_sha256)
    intent, selected, terms, terminal = _intent(job, candidate, purpose, query, limit)
    if type(approval) is not str or not 1 <= len(approval) <= 256:
        raise PermissionError("Exact search approval required")

    def policy():
        if any(guardian.policy.evaluate(action) != Decision.APPROVAL_REQUIRED
               for action in (APPROVE, reader.ELIGIBILITY, classes.REVIEW)):
            raise PermissionError("Explicit search and source approval policy required")

    with worker_lease(directory_fd) as owned:
        ledger._durable(db)
        identity = ledger._file_identity(db, owned)
        with ledger._transaction(db, write=False):
            progress = ledger._load(db, job, check)
            if progress.completed != progress.total or progress.checkpoint_sha256[-1] != terminal:
                raise PermissionError("Knowledge provenance incomplete")

        with guardian.lock:
            check()
            policy()
            guardian.require(APPROVE, scope=intent, approval=approval)
            check()

        actual, records = reference._canonical_records(
            guardian, scope, claim, candidate, source_approval, stop, check)
        ranked = _rank(records, selected, progress, terms, check)
        result = SearchResult(job.identity, actual.source_sha256, actual.identity,
                              job.plan.identity, terminal, purpose, ranked[:limit],
                              len(ranked), len(selected))
        with guardian.authorized_publication(epoch, _ACTIONS), ledger._transaction(db, write=False):
            ledger._recheck(db, owned, identity)
            policy()
            if ledger._load(db, job, check) != progress:
                raise ValueError("Search provenance changed")
            check()
            return result
