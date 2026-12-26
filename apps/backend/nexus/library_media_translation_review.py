"""Internal exact human-review handoff; no autoapproval or playback."""
from dataclasses import dataclass, field

from . import library_media_subtitles as s
from . import library_media_translation as t
from . import library_media_translation_progress as p
from . import library_media_store as store
from .library_catalog_guardian import _authorize, _cancelled


@dataclass(frozen=True)
class ReviewedPlan:
    candidate_sha256: str
    review_sha256: str
    changed_indices: tuple[int, ...]
    intent: store.Intent
    proposals: tuple[s.Translation, ...] = field(repr=False)


def guarded_prepare_review(guardian, db, source, scope, entry, decisions, *,
                           expected_candidate_sha256, eligibility_evidence_sha256,
                           cancelled, **inputs):
    """Every cue must be explicitly accepted or corrected by the caller.

    Decisions are proposed human choices, not proof of human involvement.
    No token generated here; the independent review approval binds the
    exact candidate, final output and destination at publication.
    """
    epoch = _authorize(guardian, (p.INSPECT,))
    stop = lambda: _cancelled(guardian, epoch, cancelled)
    p._stop(stop)
    state, candidate = p.guarded_inspect(guardian, db, source, cancelled=stop, **inputs)
    if (candidate is None or state.completed != state.total
            or t._hash(expected_candidate_sha256) != candidate.identity):
        raise ValueError("Exact completed candidate required for review")
    if type(scope) is not store.Scope or type(decisions) is not tuple:
        raise ValueError("Expected explicit complete cue decisions")
    final = s.derive_ptbr(source, decisions,
                          source_language_claim=inputs["source_language_claim"])
    changed = tuple(item.index for item, decision in zip(candidate.cues, decisions, strict=True)
                    if item.translated_text != decision.text)
    # Retain a digest of all accepted/corrected text via the final SRT hash;
    # both machine candidate and reviewer-chosen exact output remain bound.
    review_sha = t._digest(t._json(["library-translation-human-review-v1",
        candidate.identity, final.source_sha256, final.output_sha256, list(changed)]))
    intent = store.Intent(entry, final.source_sha256, final.output_sha256,
        eligibility_evidence_sha256, final.source_language_claim, review_sha)
    intent.approval_scope(scope)
    p._stop(stop)
    return ReviewedPlan(candidate.identity, review_sha, changed, intent, decisions)


def guarded_publish_reviewed(guardian, db, source, scope, entry, decisions, *,
                             expected_candidate_sha256, expected_review_sha256,
                             eligibility_evidence_sha256, eligibility_approval,
                             review_approval, cancelled, **inputs):
    """Recompute exact review inputs and consume both independent approvals."""
    epoch = _authorize(guardian, (p.INSPECT, store.READ, store.PUBLISH))
    stop = lambda: _cancelled(guardian, epoch, cancelled)
    plan = guarded_prepare_review(guardian, db, source, scope, entry, decisions,
        expected_candidate_sha256=expected_candidate_sha256,
        eligibility_evidence_sha256=eligibility_evidence_sha256, cancelled=stop, **inputs)
    if t._hash(expected_review_sha256) != plan.review_sha256:
        raise PermissionError("Review changed after approval")
    p._stop(stop)
    return store.guarded_publish(guardian, scope, plan.intent, plan.proposals,
        approval=eligibility_approval, review_approval=review_approval, cancelled=stop)
