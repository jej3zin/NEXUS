"""Bounded offline translation candidate data contract, not a model runner."""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import re

from . import library_media_subtitles as subtitles

MAX_SOURCE = 16 * 1024
MAX_REQUEST = 32 * 1024
MAX_RESPONSE = 32 * 1024
MAX_CUES = 24
MAX_GLOSSARY = 32
MAX_TERM = 64
_HASH = re.compile(r"[0-9a-f]{64}", re.ASCII)
POLICY = "library-translation-v1"


def _digest(data):
    return sha256(data).hexdigest()


def _hash(value):
    if type(value) is not str or not _HASH.fullmatch(value):
        raise ValueError("Invalid translation identity")
    return value


def _json(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate translation response field")
        result[key] = value
    return result


def _term(value):
    if (type(value) is not str or not 1 <= len(value) <= MAX_TERM
            or "\n" in value or value != value.strip()):
        raise ValueError("Invalid bounded glossary term")
    return subtitles._text(value)


@dataclass(frozen=True)
class GlossaryTerm:
    source: str = field(repr=False)
    target: str = field(repr=False)

    def __post_init__(self):
        _term(self.source)
        _term(self.target)


@dataclass(frozen=True)
class TranslationProfile:
    """Expected artifact identities, not verification or authorization."""
    engine_sha256_claim: str
    model_sha256_claim: str

    def __post_init__(self):
        _hash(self.engine_sha256_claim)
        _hash(self.model_sha256_claim)


@dataclass(frozen=True)
class TranslationRequest:
    source_sha256: str
    request_sha256: str
    glossary_sha256: str
    source_language_claim: str
    cue_count: int
    profile: TranslationProfile
    payload: bytes = field(repr=False)
    target_language: str = field(default="pt-BR", init=False)


def prepare_request(source: bytes, *, expected_source_sha256: str,
                    source_language_claim: str, glossary: tuple[GlossaryTerm, ...],
                    profile: TranslationProfile) -> TranslationRequest:
    """Small complete SRT document as data; no execution, prompt or authority."""
    _hash(expected_source_sha256)
    if (type(source) is not bytes or not 1 <= len(source) <= MAX_SOURCE
            or _digest(source) != expected_source_sha256
            or type(source_language_claim) is not str
            or not subtitles._LANGUAGE.fullmatch(source_language_claim)
            or source_language_claim in ("und", "mul")
            or type(profile) is not TranslationProfile):
        raise ValueError("Invalid source identity, language or translation profile")
    profile.__post_init__()
    if type(glossary) is not tuple or len(glossary) > MAX_GLOSSARY:
        raise ValueError("Invalid glossary collection")
    terms = []
    seen = set()
    for term in glossary:
        if type(term) is not GlossaryTerm:
            raise ValueError("Expected glossary term")
        term.__post_init__()
        key = term.source.casefold()
        if key in seen:
            raise ValueError("Ambiguous glossary source term")
        seen.add(key)
        terms.append({"source": term.source, "target": term.target})
    cues = subtitles.parse_srt(source)
    if len(cues) > MAX_CUES:
        raise ValueError("Translation document exceeds cue budget")
    glossary_digest = _digest(_json(terms))
    payload = _json({
        "policy": POLICY, "source_sha256": expected_source_sha256,
        "source_language_claim": source_language_claim, "target_language": "pt-BR",
        "engine_sha256_claim": profile.engine_sha256_claim,
        "model_sha256_claim": profile.model_sha256_claim,
        "glossary": terms, "glossary_sha256": glossary_digest,
        "cues": [{"index": cue.index, "start_ms": cue.start_ms,
                  "end_ms": cue.end_ms, "text": cue.text} for cue in cues],
    })
    if len(payload) > MAX_REQUEST:
        raise ValueError("Translation request exceeds budget")
    return TranslationRequest(expected_source_sha256, _digest(payload), glossary_digest,
                              source_language_claim, len(cues), profile, payload)


@dataclass(frozen=True)
class ReviewCue:
    index: int
    start_ms: int
    end_ms: int
    original_text: str = field(repr=False)
    translated_text: str = field(repr=False)
    flags: tuple[str, ...]


@dataclass(frozen=True)
class TranslationCandidate:
    request_sha256: str
    glossary_sha256: str
    response_sha256: str
    profile: TranslationProfile
    derivative: subtitles.Derivative
    proposals: tuple[subtitles.Translation, ...] = field(repr=False)
    review: tuple[ReviewCue, ...] = field(repr=False)
    review_required: bool = field(default=True, init=False)
    production_qualified: bool = field(default=False, init=False)


def _contains(text, term):
    # Advisory literal word-boundary matching, not semantic assessment.
    return re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)",
                     text.casefold()) is not None


def accept_candidate(source: bytes, raw: bytes, *, expected_source_sha256: str,
                     expected_request_sha256: str, source_language_claim: str,
                     glossary: tuple[GlossaryTerm, ...], profile: TranslationProfile,
                     exit_code: int) -> TranslationCandidate:
    """Rebind trusted request inputs and parse only exact ordered cue proposals.

    The controller-supplied digest and exit code are claims until a qualified
    offline runner binds them to the actual execution. This cannot publish,
    grant permissions, detect language or certify semantic fidelity.
    """
    if type(exit_code) is not int or exit_code != 0:
        raise ValueError("Translation engine failed")
    _hash(expected_request_sha256)
    request = prepare_request(source, expected_source_sha256=expected_source_sha256,
                              source_language_claim=source_language_claim,
                              glossary=glossary, profile=profile)
    if request.request_sha256 != expected_request_sha256:
        raise ValueError("Translation request identity mismatch")
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RESPONSE:
        raise ValueError("Invalid translation response budget")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed translation response") from exc
    if type(data) is not dict or set(data) != {"translations"}:
        raise ValueError("Unexpected translation response shape")
    items = data["translations"]
    if type(items) is not list or len(items) != request.cue_count:
        raise ValueError("Exact translation coverage required")
    proposals = []
    for index, item in enumerate(items, 1):
        if (type(item) is not dict or set(item) != {"index", "text"}
                or type(item["index"]) is not int or item["index"] != index):
            raise ValueError("Unexpected translation cue identity")
        proposals.append(subtitles.Translation(index, item["text"]))
    proposals = tuple(proposals)
    derived = subtitles.derive_ptbr(source, proposals,
                                    source_language_claim=source_language_claim)
    flags = {}
    for flag in derived.review_flags:
        flags.setdefault(flag.index, []).append(flag.reason)
    review = []
    for cue, proposal in zip(subtitles.parse_srt(source), proposals, strict=True):
        reasons = flags.get(cue.index, [])
        if any(_contains(cue.text, term.source) and not _contains(proposal.text, term.target)
               for term in glossary):
            reasons.append("glossary_review")
        review.append(ReviewCue(cue.index, cue.start_ms, cue.end_ms, cue.text,
                                proposal.text, tuple(reasons)))
    return TranslationCandidate(request.request_sha256, request.glossary_sha256,
                                _digest(raw), profile, derived, proposals, tuple(review))
