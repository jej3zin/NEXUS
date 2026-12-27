"""Local, review-only reference handoff, using the canonical ingestion parser.

Never stage generic learning proposals: they do not preserve class routing.
No memory, index, model, network or API access. Trusted controller only.
"""
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest

from . import knowledge_stage
from . import library_knowledge_classification as classes
from . import library_knowledge_progress as ledger
from . import library_knowledge_reader as reader
from .guardian import Decision
from .library_knowledge_preview import _digest
from .library_quarantine_worker import worker_lease

REFERENCE = "library.knowledge.reference.read"
APPROVE = "library.knowledge.reference.approve"
_ACTIONS = (REFERENCE, ledger.INSPECT, reader.READ, reader.PREVIEW)


@dataclass(frozen=True)
class Reference:
    job_sha256: str
    source_sha256: str
    preview_sha256: str
    classification_sha256: str
    checkpoint_sha256: str
    ordinal: int
    record_sha256: str
    purpose: classes.ReferencePurpose
    evidence_class: classes.EvidenceClass
    content: str = field(repr=False)
    review_required: bool = field(default=True, init=False)
    factual_verification: bool = field(default=False, init=False)
    production_qualified: bool = field(default=False, init=False)


def _selection(job, candidate, purpose, ordinal):
    if type(ordinal) is not int:
        raise ValueError("Exact reference ordinal required")
    choices = classes.reference_candidates(
        candidate, job.plan.decisions, purpose=purpose,
        expected_plan_sha256=job.plan.identity)
    for decision in choices:
        if decision.ordinal == ordinal:
            return decision
    raise PermissionError("Reference unavailable for requested class or purpose")


def _scope(job, candidate, purpose, ordinal):
    decision = _selection(job, candidate, purpose, ordinal)
    previous = job.identity
    for item in job.plan.decisions:
        previous = ledger._checkpoint_digest(job, previous, item)
    return "library.knowledge.reference.v1:" + ledger._hash([
        job.identity, previous, purpose.value, ordinal, decision.record_sha256])


def approval_scope(scope, claim, candidate, decisions, *, purpose, ordinal):
    """Pure proposal, not approval or evidence of completed progress."""
    return _scope(ledger.plan(scope, claim, candidate, decisions),
                  candidate, purpose, ordinal)


def _canonical_records(guardian, scope, claim, candidate, source_approval, stop, check, *, observation=None):
    """Shared trusted observation, checked against every ordered occurrence."""
    actual, data = reader._observe(guardian, scope, claim, approval=source_approval,
                                   cancelled=stop,**({} if observation is None else {"observation":observation}))
    if actual != candidate:
        raise PermissionError("Reference source changed")
    meta, records = knowledge_stage.manifest(claim.kind, data)
    check()
    if (meta["file_digest"] != candidate.source_sha256
            or meta["digest"] != candidate.batch_sha256
            or tuple(r.digest for r in records) != candidate.record_sha256):
        raise ValueError("Canonical reference manifest changed")
    for ordinal, (record, digest) in enumerate(zip(records, candidate.record_sha256), 1):
        check()
        if (record.ordinal != ordinal
                or not compare_digest(sha256(record.content.encode("utf-8")).hexdigest(), _digest(digest))):
            raise ValueError("Reference occurrence changed")
    return actual, records


def guarded_reference(guardian, db, directory_fd, scope, claim, candidate, decisions, *,
                      expected_job_sha256, purpose, ordinal, approval, source_approval,
                      cancelled):
    """Revalidate a completed ledger and exact source; return one unverified record.

    Independent one-use reference approval and fresh source eligibility approval
    are required. Output refers to the observed immutable bytes, not to a promise
    of future source availability or to fact verification.
    """
    epoch, stop, check = ledger._checks(guardian, _ACTIONS, cancelled)
    job = ledger._expected(scope, claim, candidate, decisions, expected_job_sha256)
    decision = _selection(job, candidate, purpose, ordinal)
    intent = _scope(job, candidate, purpose, ordinal)
    if type(approval) is not str or not 1 <= len(approval) <= 256:
        raise PermissionError("Exact reference approval required")

    def policy():
        if any(guardian.policy.evaluate(action) != Decision.APPROVAL_REQUIRED
               for action in (APPROVE, reader.ELIGIBILITY, classes.REVIEW)):
            raise PermissionError("Explicit reference and source approval policy required")

    with worker_lease(directory_fd) as owned:
        ledger._durable(db)
        identity = ledger._file_identity(db, owned)
        with ledger._transaction(db, write=False):
            progress = ledger._load(db, job, check)
            if progress.completed != progress.total:
                raise PermissionError("Knowledge provenance incomplete")

        with guardian.lock:
            check()
            policy()
            guardian.require(APPROVE, scope=intent, approval=approval)
            check()

        actual, records = _canonical_records(guardian, scope, claim, candidate,
                                             source_approval, stop, check)
        record = records[ordinal-1]
        result = Reference(job.identity, actual.source_sha256, actual.identity, job.plan.identity,
                           progress.checkpoint_sha256[ordinal-1], ordinal, decision.record_sha256,
                           purpose, decision.evidence_class, record.content)
        with guardian.authorized_publication(epoch, _ACTIONS), ledger._transaction(db, write=False):
            ledger._recheck(db, owned, identity)
            policy()
            if ledger._load(db, job, check) != progress:
                raise ValueError("Reference provenance changed")
            check()
            return result
