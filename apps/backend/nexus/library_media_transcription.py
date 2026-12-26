"""Bounded offline Whisper.cpp candidate contract. No execution or authority."""
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
import json
import re
import wave

from .library_media_subtitles import Cue, render_srt, _timestamp

RATE = 16000
MAX_PCM = RATE * 2 * 30
MAX_MODEL = 512 * 1024 * 1024
MAX_JSON = 128 * 1024
MAX_SEGMENTS = 256
MODEL_PATH = "/model/model.bin"
AUDIO_PATH = "/input/audio.wav"
OUTPUT_PREFIX = "/output/transcript"
ENGINE_PATH = "/engine/whisper-cli"
_HASH = re.compile(r"[0-9a-f]{64}", re.ASCII)
_LANGUAGE = re.compile(r"[a-z]{2,3}", re.ASCII)


@dataclass(frozen=True)
class SpeechProfile:
    """Expected artifact identities, not evidence of verification or approval."""
    engine_sha256: str
    model_sha256: str
    model_bytes: int
    model_type: str
    threads: int = 2

    def __post_init__(self):
        if (any(type(h) is not str or not _HASH.fullmatch(h)
                for h in (self.engine_sha256, self.model_sha256))
                or type(self.model_bytes) is not int
                or not 1 <= self.model_bytes <= MAX_MODEL
                or type(self.model_type) is not str
                or self.model_type not in ("tiny", "base")
                or type(self.threads) is not int or not 1 <= self.threads <= 4):
            raise ValueError("Invalid bounded speech profile")


@dataclass(frozen=True)
class SpeechInput:
    pcm_sha256: str
    wav_sha256: str
    samples: int
    wav: bytes = field(repr=False)


def prepare_audio(pcm: bytes, *, expected_sha256: str) -> SpeechInput:
    """Single 16kHz mono signed-16-bit LE window, no untrusted WAV headers."""
    if (type(pcm) is not bytes or not 2 <= len(pcm) <= MAX_PCM
            or len(pcm) % 2 or type(expected_sha256) is not str
            or not _HASH.fullmatch(expected_sha256)
            or sha256(pcm).hexdigest() != expected_sha256):
        raise ValueError("Invalid PCM window or identity")
    if not any(pcm):
        raise ValueError("Exact digital silence; no transcription candidate")
    # Nonzero PCM is not proof of speech. No VAD or language claim here.
    stream = BytesIO()
    with wave.open(stream, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(RATE)
        writer.writeframes(pcm)
    payload = stream.getvalue()
    return SpeechInput(expected_sha256, sha256(payload).hexdigest(),
                       len(pcm) // 2, payload)


def candidate_argv(profile: SpeechProfile) -> tuple[str, ...]:
    """Fixed sandbox paths, CPU-only, no translation, prompt or arbitrary flags.

    A future qualified runner must verify/pin artifacts, restrict paths, apply
    Guardian, enforce sandbox/cgroup/output/deadline and check process cleanup.
    This tuple by itself does not provide those protections.
    """
    if type(profile) is not SpeechProfile:
        raise ValueError("Expected speech profile")
    profile.__post_init__()
    return (ENGINE_PATH, "-m", MODEL_PATH, "-f", AUDIO_PATH, "-l", "auto",
            "-ng", "-t", str(profile.threads), "-p", "1", "-oj", "-of",
            OUTPUT_PREFIX)


def diagnostic_pt_argv(profile: SpeechProfile) -> tuple[str, ...]:
    """Only the explicit, nonqualifying Portuguese diagnostic differs."""
    argv = candidate_argv(profile)
    index = argv.index("-l") + 1
    return argv[:index] + ("pt",) + argv[index+1:]


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate speech JSON field")
        result[key] = value
    return result


def _keys(obj, names):
    if type(obj) is not dict or set(obj) != set(names.split()):
        raise ValueError("Unexpected speech JSON shape")


def _model_metadata(model, profile):
    _keys(model, "type multilingual vocab audio text mels ftype")
    if model["type"] != profile.model_type or model["multilingual"] is not True:
        raise ValueError("Unexpected multilingual model claim")
    for key in ("vocab", "mels", "ftype"):
        if type(model[key]) is not int or not 0 <= model[key] <= 1_000_000:
            raise ValueError("Invalid model metadata")
    for key in ("audio", "text"):
        _keys(model[key], "ctx state head layer")
        if any(type(v) is not int or not 1 <= v <= 1_000_000
               for v in model[key].values()):
            raise ValueError("Invalid model dimensions")
    if not model["vocab"] or not model["mels"]:
        raise ValueError("Invalid model metadata")


@dataclass(frozen=True)
class SpeechCandidate:
    pcm_sha256: str
    wav_sha256: str
    engine_sha256_claim: str
    model_sha256_claim: str
    model_bytes_claim: int
    model_type_claim: str
    threads: int
    samples: int
    language_claim: str
    native_output_sha256: str
    subtitle_sha256: str
    cue_count: int
    subtitle: bytes = field(repr=False)
    requested_language: str = "auto"
    review_required: bool = field(default=True, init=False)
    production_qualified: bool = field(default=False, init=False)


def accept_candidate(pcm: bytes, raw: bytes, *, expected_sha256: str,
                     profile: SpeechProfile, exit_code: int) -> SpeechCandidate:
    """Validate automatic-language output; never accept forced language."""
    return _accept_candidate(pcm, raw, expected_sha256=expected_sha256,
                             profile=profile, exit_code=exit_code, requested_language="auto")


def accept_forced_pt_diagnostic(pcm: bytes, raw: bytes, *, expected_sha256: str,
                                profile: SpeechProfile, exit_code: int) -> SpeechCandidate:
    """Accept only explicit Portuguese output, not automatic language evidence."""
    return _accept_candidate(pcm, raw, expected_sha256=expected_sha256,
                             profile=profile, exit_code=exit_code, requested_language="pt")


def _accept_candidate(pcm: bytes, raw: bytes, *, expected_sha256: str,
                      profile: SpeechProfile, exit_code: int,
                      requested_language: str) -> SpeechCandidate:
    """Restricted non-full JSON; review required, no production authority."""
    if requested_language not in ("auto", "pt"):
        raise ValueError("Unsupported speech request mode")
    if type(exit_code) is not int or exit_code != 0:
        raise ValueError("Speech engine failed")
    candidate_argv(profile)
    audio = prepare_audio(pcm, expected_sha256=expected_sha256)
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_JSON:
        raise ValueError("Invalid speech output budget")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed speech output") from exc
    _keys(data, "systeminfo model params result transcription")
    if type(data["systeminfo"]) is not str or not 1 <= len(data["systeminfo"]) <= 8192:
        raise ValueError("Invalid system metadata")
    _model_metadata(data["model"], profile)
    params, result = data["params"], data["result"]
    _keys(params, "model language translate")
    if (params["model"] != MODEL_PATH or params["language"] != requested_language
            or params["translate"] is not False):
        raise ValueError("Unexpected speech execution claim")
    _keys(result, "language")
    language = result["language"]
    if (type(language) is not str or not _LANGUAGE.fullmatch(language)
            or language == "und"
            or (requested_language == "pt" and language != "pt")):
        raise ValueError("Invalid language claim")
    segments = data["transcription"]
    if type(segments) is not list or not 1 <= len(segments) <= MAX_SEGMENTS:
        raise ValueError("Empty/inconclusive or excessive transcription")
    cues = []
    for index, segment in enumerate(segments, 1):
        _keys(segment, "timestamps offsets text")
        timestamps, offsets = segment["timestamps"], segment["offsets"]
        _keys(timestamps, "from to")
        _keys(offsets, "from to")
        start, end = offsets["from"], offsets["to"]
        if (type(start) is not int or type(end) is not int
                or not 0 <= start < end <= audio.samples * 1000 // RATE
                or start % 10 or end % 10
                or timestamps["from"] != _timestamp(start)
                or timestamps["to"] != _timestamp(end)):
            raise ValueError("Speech timestamp disagreement or out of window")
        cues.append(Cue(index, start, end, segment["text"]))
    subtitle = render_srt(tuple(cues))
    return SpeechCandidate(audio.pcm_sha256, audio.wav_sha256,
                           profile.engine_sha256, profile.model_sha256,
                           profile.model_bytes, profile.model_type, profile.threads,
                           audio.samples, language, sha256(raw).hexdigest(),
                           sha256(subtitle).hexdigest(), len(cues), subtitle,
                           requested_language=requested_language)
