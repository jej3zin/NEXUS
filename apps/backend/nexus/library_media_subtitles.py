"""Pure, bounded SRT derivative contract. No I/O, model, authority or player."""
from dataclasses import dataclass, field
from hashlib import sha256
import re
import unicodedata

MAX_BYTES = 2 * 1024 * 1024
MAX_CUES = 10_000
MAX_END_MS = 24 * 60 * 60 * 1000
MAX_DURATION_MS = 120_000
MAX_CUE_CHARS = 512
MAX_LINES = 4
_TIME = r"([0-9]{2}):([0-9]{2}):([0-9]{2}),([0-9]{3})"
_TIMING = re.compile(_TIME + r" --> " + _TIME, re.ASCII)
_LANGUAGE = re.compile(r"[a-z]{2,3}(?:-[A-Z]{2})?", re.ASCII)


def _text(value):
    if type(value) is not str or not 1 <= len(value) <= MAX_CUE_CHARS:
        raise ValueError("Invalid cue text size")
    lines = value.split("\n")
    if len(lines) > MAX_LINES or any(not line.strip() for line in lines):
        raise ValueError("Empty or excessive cue lines")
    # Conservative plain-text profile: not a general HTML/ASS renderer.
    if any(c in "<>{}" or (c != "\n" and unicodedata.category(c)[0] == "C")
           or c in "\u2028\u2029" for c in value):
        raise ValueError("Markup or unsupported control in cue")
    return value


@dataclass(frozen=True)
class Cue:
    index: int
    start_ms: int
    end_ms: int
    text: str = field(repr=False)

    def __post_init__(self):
        if (type(self.index) is not int or not 1 <= self.index <= MAX_CUES
                or type(self.start_ms) is not int or type(self.end_ms) is not int
                or not 0 <= self.start_ms < self.end_ms < MAX_END_MS
                or self.end_ms - self.start_ms > MAX_DURATION_MS):
            raise ValueError("Invalid bounded cue timing/index")
        _text(self.text)


def _milliseconds(groups):
    h, m, s, ms = map(int, groups)
    if h >= 24 or m >= 60 or s >= 60:
        raise ValueError("Invalid timestamp")
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def _timestamp(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, s = divmod(seconds, 60)
    h, m = divmod(minutes, 60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def _validate(cues):
    if type(cues) is not tuple or not 1 <= len(cues) <= MAX_CUES:
        raise ValueError("Invalid bounded cue collection")
    previous_end = 0
    for index, cue in enumerate(cues, 1):
        if type(cue) is not Cue:
            raise ValueError("Expected cue")
        cue.__post_init__()
        if cue.index != index or cue.start_ms < previous_end:
            raise ValueError("Nonsequential or overlapping cues")
        previous_end = cue.end_ms


def parse_srt(data: bytes) -> tuple[Cue, ...]:
    """Strict UTF-8 SRT subset; unsupported layouts fail closed, never repaired."""
    if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
        raise ValueError("Invalid bounded SRT input")
    decoded = data.decode("utf-8-sig").replace("\r\n", "\n")
    if "\r" in decoded:
        raise ValueError("Unsupported newline")
    blocks = decoded.rstrip("\n").split("\n\n", MAX_CUES)
    if len(blocks) > MAX_CUES:
        raise ValueError("Too many cues")
    cues = []
    for index, block in enumerate(blocks, 1):
        lines = block.split("\n", MAX_LINES + 2)
        if not 3 <= len(lines) <= MAX_LINES + 2 or lines[0] != str(index):
            raise ValueError("Invalid cue structure/index")
        timing = _TIMING.fullmatch(lines[1])
        if not timing:
            raise ValueError("Invalid timing line")
        groups = timing.groups()
        cues.append(Cue(index, _milliseconds(groups[:4]), _milliseconds(groups[4:]),
                        "\n".join(lines[2:])))
    result = tuple(cues)
    _validate(result)
    return result


def render_srt(cues: tuple[Cue, ...]) -> bytes:
    """Canonical LF/UTF-8 derivative; never overwrites source."""
    _validate(cues)
    parts = []
    size = 0
    for cue in cues:
        part = (f"{cue.index}\n{_timestamp(cue.start_ms)} --> {_timestamp(cue.end_ms)}\n"
                f"{cue.text}\n\n").encode("utf-8")
        size += len(part)
        if size > MAX_BYTES:
            raise ValueError("Derivative exceeds byte limit")
        parts.append(part)
    return b"".join(parts)


@dataclass(frozen=True)
class Translation:
    index: int
    text: str = field(repr=False)

    def __post_init__(self):
        if type(self.index) is not int or not 1 <= self.index <= MAX_CUES:
            raise ValueError("Invalid translation index")
        _text(self.text)


@dataclass(frozen=True)
class ReviewFlag:
    index: int
    reason: str


@dataclass(frozen=True)
class Derivative:
    source_sha256: str
    output_sha256: str
    source_language_claim: str
    target_language: str
    cue_count: int
    output: bytes = field(repr=False)
    review_flags: tuple[ReviewFlag, ...]
    # Flags are advisory; no flags is NOT proof of correct translation.
    @property
    def review_required(self):
        return True


def derive_ptbr(source: bytes, proposals: tuple[Translation, ...], *,
                source_language_claim: str) -> Derivative:
    """Pair explicit untrusted translations with exact original cue boundaries.

    This does not detect language, translate, check semantic fidelity, authorize
    publication or verify source-media identity. Caller-supplied language is a claim.
    """
    if (type(source_language_claim) is not str
            or not _LANGUAGE.fullmatch(source_language_claim)):
        raise ValueError("Expected bounded explicit language claim")
    cues = parse_srt(source)
    if type(proposals) is not tuple or len(proposals) != len(cues):
        raise ValueError("Exact translation coverage required")
    output = []
    flags = []
    for cue, proposal in zip(cues, proposals, strict=True):
        if type(proposal) is not Translation or proposal.index != cue.index:
            raise ValueError("Translation cue identity mismatch")
        proposal.__post_init__()
        output.append(Cue(cue.index, cue.start_ms, cue.end_ms, proposal.text))
        if any(len(line) > 42 for line in proposal.text.split("\n")):
            flags.append(ReviewFlag(cue.index, "long_line"))
        if len(proposal.text.replace("\n", "")) * 1000 > 20 * (cue.end_ms - cue.start_ms):
            flags.append(ReviewFlag(cue.index, "reading_speed"))
        if proposal.text == cue.text:
            flags.append(ReviewFlag(cue.index, "unchanged_text"))
    derivative = render_srt(tuple(output))
    return Derivative(sha256(source).hexdigest(), sha256(derivative).hexdigest(),
                      source_language_claim, "pt-BR", len(cues), derivative, tuple(flags))
