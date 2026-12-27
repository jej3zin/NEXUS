"""Experimental Guardian-gated semantic fixture coordinator; no live provider.

Trusted controller only. The supplied fixture admission context owns any
runner lifetime and joins its workers before exit. It is not a sandbox,
artifact verifier or native resource admission claim. The returned ranking
is digest-only, review-only and never a reference or memory grant.
"""
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from .guardian import Decision
from . import library_knowledge_classification as classes
from . import library_knowledge_progress as ledger
from . import library_knowledge_reader as reader
from . import library_knowledge_reference as reference
from . import library_knowledge_search_batch as batch
from . import library_knowledge_semantic_rank as ranker
from .library_knowledge_preview import _digest
from .library_quarantine_worker import worker_lease

RUN = "library.knowledge.semantic.execute.fixture"
PUBLISH = "library.knowledge.semantic.result.fixture"
SELECT_APPROVE = "library.knowledge.semantic.selection.approve"
INFER_APPROVE = "library.knowledge.semantic.inference.fixture.approve"
PUBLISH_APPROVE = "library.knowledge.semantic.result.fixture.approve"
ACTIONS = (RUN, PUBLISH, ledger.INSPECT, reader.READ, reader.PREVIEW,
           "models.read", "models.embed", "resources.read")
APPROVALS = (SELECT_APPROVE, INFER_APPROVE, PUBLISH_APPROVE, reader.ELIGIBILITY, classes.REVIEW)
MAX_SECONDS = 60
MAX_INPUT_BYTES = 4096
MAX_TOTAL_BYTES = 32768


@dataclass(frozen=True)
class Grant:
    job_sha256: str
    source_approval: str = field(repr=False)


@dataclass(frozen=True)
class Attempt:
    identity: str
    plan_sha256: str
    request_sha256: tuple[str, ...]
    timeout_seconds: int
    epoch: int


@dataclass(frozen=True)
class Input:
    request: ranker.EmbeddingRequest
    content: str = field(repr=False)


@dataclass(frozen=True)
class Response:
    attempt_sha256: str
    evidence: tuple[ranker.VectorEvidence, ...] = field(repr=False)


@dataclass(frozen=True)
class Result:
    attempt_sha256: str
    ranking: ranker.Ranking
    fixture_only: bool = field(default=True, init=False)
    production_qualified: bool = field(default=False, init=False)


def _scopes(requests, timeout_seconds):
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= MAX_SECONDS:
        raise ValueError("Invalid semantic fixture deadline")
    key = ledger._hash(["library-semantic-fixture-intent-v1", requests[0].plan_sha256,
                        [x.identity for x in requests], timeout_seconds,
                        MAX_INPUT_BYTES, MAX_TOTAL_BYTES])
    return {action: action+":v1:"+key for action in (SELECT_APPROVE, INFER_APPROVE, PUBLISH_APPROVE)}


def approval_scopes(sources, *, timeout_seconds=MAX_SECONDS, **intent):
    """Pure exact scopes, not grants or confirmation of the selected model."""
    return _scopes(ranker.requests(sources, **intent), timeout_seconds)


def _tokens(grants, jobs, tokens):
    if type(grants) is not tuple or len(grants) != len(jobs):
        raise PermissionError("One exact eligibility grant per selected job required")
    mapped = {}
    used = set()
    for token in tokens:
        if type(token) is not str or not 1 <= len(token) <= 256 or token in used:
            raise PermissionError("Independent exact semantic approval required")
        used.add(token)
    for grant in grants:
        if type(grant) is not Grant:
            raise PermissionError("Invalid semantic source grant")
        key = _digest(grant.job_sha256)
        token = grant.source_approval
        if (key in mapped or type(token) is not str or not 1 <= len(token) <= 256 or token in used):
            raise PermissionError("Independent exact eligibility grant required")
        mapped[key] = token
        used.add(token)
    if set(mapped) != {item[1].identity for item in jobs}:
        raise PermissionError("Semantic source grant selection changed")
    return mapped


def _policy(guardian):
    if (any(guardian.policy.evaluate(action) != Decision.APPROVAL_REQUIRED for action in APPROVALS)
            or any(guardian.policy.evaluate(action) != Decision.ALLOW for action in ACTIONS)):
        raise PermissionError("Explicit independent semantic fixture policy required")


def _input(request, content):
    if type(content) is not str:
        raise ValueError("Expected exact canonical embedding text")
    encoded = content.encode("utf-8")
    # Conservative fixture byte budget, not proof of tokenizer behavior.
    if (not 1 <= len(encoded) <= min(MAX_INPUT_BYTES, request.profile.context_tokens)
            or sha256(encoded).hexdigest() != request.input_sha256):
        raise ValueError("Embedding input changed or exceeds fixture byte budget")
    return Input(request, content), len(encoded)


def guarded_execute_fixture(guardian, db, directory_fd, sources, *, grants,
                            selection_approval, inference_approval, publication_approval,
                            admit_fixture, cancelled, timeout_seconds=MAX_SECONDS, **intent):
    """One bounded, cooperatively cancellable fixture attempt. No retries.

    admit_fixture(attempt, stop, deadline) is a trusted context manager factory
    yielding a callable runner(attempt, inputs, stop, deadline). No arbitrary
    callback from a user route/model is supported. Runner response is a claim.
    """
    if not callable(admit_fixture) or not callable(cancelled):
        raise ValueError("Trusted fixture controls required")
    requests = ranker.requests(sources, **intent)
    scopes = _scopes(requests, timeout_seconds)
    _, jobs = batch._plan(sources, intent["purpose"], intent["query"], intent["limit"])
    tokens = (selection_approval, inference_approval, publication_approval)
    mapped = _tokens(grants, jobs, tokens)
    deadline = monotonic()+timeout_seconds
    epoch, ledger_stop, ledger_check = ledger._checks(
        guardian, ACTIONS, lambda: cancelled() or monotonic() >= deadline)

    def stop():
        return ledger_stop() or any(guardian.policy.evaluate(a) != Decision.ALLOW for a in ACTIONS) or any(
            guardian.policy.evaluate(a) != Decision.APPROVAL_REQUIRED for a in APPROVALS)

    def check():
        ledger_check()
        _policy(guardian)

    check()
    attempt = Attempt(ledger._hash(["library-semantic-fixture-attempt-v1", uuid4().hex,
                         scopes[INFER_APPROVE], epoch]), requests[0].plan_sha256,
                      tuple(r.identity for r in requests), timeout_seconds, epoch)
    with worker_lease(directory_fd) as owned:
        ledger._durable(db)
        identity = ledger._file_identity(db, owned)
        progress = {}
        observations = {}
        with ledger._transaction(db, write=False):
            for _, job, _, _, _, terminal in jobs:
                current = ledger._load(db, job, check)
                if current.completed != current.total or current.checkpoint_sha256[-1] != terminal:
                    raise PermissionError("Semantic provenance incomplete")
                progress[job.identity] = current

        def recheck():
            check()
            ledger._recheck(db, owned, identity)
            for source, job, _, _, _, _ in jobs:
                if ledger._load(db, job, check) != progress[job.identity]:
                    raise ValueError("Semantic provenance changed")
                reader._recheck_observation(source.scope, source.claim, observations[job.identity], check)

        with guardian.lock:
            check()
            for action, token in zip((SELECT_APPROVE, INFER_APPROVE, PUBLISH_APPROVE), tokens):
                guardian.require(action, scope=scopes[action], approval=token)
                check()
        # Resource admission before any payload read. Context owns cleanup;
        # publication occurs only after it exits normally.
        with admit_fixture(attempt, stop, deadline) as runner:
            check()
            if not callable(runner):
                raise ValueError("Invalid admitted fixture runner")
            value, total = _input(requests[0], intent["query"])
            inputs = [value]
            by_job = {}
            for request in requests[1:]:
                by_job.setdefault(request.occurrence.job_sha256, []).append(request)
            for source, job, _, _, _, _ in jobs:
                check()
                observation = []
                _, records = reference._canonical_records(guardian, source.scope, source.claim,
                    source.candidate, mapped[job.identity], stop, check, observation=observation)
                if len(observation) != 1:
                    raise ValueError("Exact source observation required")
                observations[job.identity] = observation[0]
                for request in by_job.get(job.identity, ()):
                    check()
                    item = request.occurrence
                    if progress[job.identity].checkpoint_sha256[item.ordinal-1] != item.checkpoint_sha256:
                        raise ValueError("Semantic occurrence checkpoint changed")
                    value, size = _input(request, records[item.ordinal-1].content)
                    total += size
                    if total > MAX_TOTAL_BYTES:
                        raise ValueError("Semantic combined input byte budget exceeded")
                    inputs.append(value)
                del records
            if tuple(item.request for item in inputs) != requests:
                raise ValueError("Semantic input coverage changed")
            with ledger._transaction(db, write=False):
                recheck()
            check()
            response = runner(attempt, tuple(inputs), stop, deadline)
            del inputs
            check()
            if type(response) is not Response or response.attempt_sha256 != attempt.identity:
                raise ValueError("Semantic fixture response attempt changed")
            result = ranker.rank(sources, **intent, evidence=response.evidence, cancelled=stop)
        with guardian.authorized_publication(epoch, ACTIONS), ledger._transaction(db, write=False):
            recheck()
            return Result(attempt.identity, result)
