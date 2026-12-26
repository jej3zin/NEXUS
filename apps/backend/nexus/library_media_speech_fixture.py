"""Generated-only native speech qualification primitives; no runtime authority."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
from time import monotonic
import unicodedata

from .library_media_subtitles import parse_srt
from .library_media_transcription import (
    AUDIO_PATH, ENGINE_PATH, MAX_JSON, MAX_PCM, MODEL_PATH, OUTPUT_PREFIX,
    SpeechProfile, accept_candidate, accept_forced_pt_diagnostic, candidate_argv,
    diagnostic_pt_argv, prepare_audio,
)
from .library_scanner_seals import seal_fd

# Narrow native fixture budget, not a claim about general model memory usage.
MAX_NATIVE_MODEL = 128 * 1024 * 1024
MAX_ENGINE = 32 * 1024 * 1024
MAX_WAV = 4 * 1024 * 1024
DIAGNOSTICS = 128 * 1024
MAX_WORD_ERROR_PERCENT = 35
ESPEAK = "/usr/bin/espeak-ng"
FFMPEG = "/usr/bin/ffmpeg"
SOURCE_WAV = "/tmp/speech.wav"
ENV = {"PATH": "/usr/bin", "HOME": "/tmp", "LC_ALL": "C", "OMP_NUM_THREADS": "2"}
FIXTURES = (
    ("en", "en-us", "The morning is quiet. Open the door and read the book. "
     "The sun is shining and the sky is blue."),
    ("pt", "pt-br", "O dia está claro. Abra a porta e leia o livro. "
     "O sol está brilhando e o céu está azul."),
)


# The original automatic gate is unchanged. This separately authored
# Portuguese sample is used only for the explicit-known-language gate.
KNOWN_PT_FIXTURES = (
    ("pt-original", FIXTURES[1]),
    ("pt-distinct", ("pt", "pt-br",
                     "Minha irmã chegou de manhã. João comprou pão e queijo. "
                     "Amanhã vamos à estação e depois comemos feijão com arroz.")),
)


@dataclass(frozen=True)
class QualificationModel:
    model_type: str
    sha256: str
    size: int


# Individually pinned upstream file revisions. A profile is a candidate,
# not an authorization or a statement that it fits the runtime cgroup.
_QUALIFICATION_MODELS = {
    "tiny": QualificationModel(
        "tiny", "be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21",
        77691713),
    "base-q8_0": QualificationModel(
        "base", "c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9",
        81768585),
}


def qualification_model(name, digest, *, size=None):
    """Bind an explicitly selected qualification profile to exact upstream bytes."""
    if type(name) is not str or name not in _QUALIFICATION_MODELS:
        raise ValueError("Unknown native speech qualification profile")
    model = _QUALIFICATION_MODELS[name]
    if type(digest) is not str or digest != model.sha256:
        raise ValueError("Digest does not match selected speech qualification profile")
    if size is not None and (type(size) is not int or size != model.size):
        raise ValueError("Size does not match selected speech qualification profile")
    if not 1 <= model.size <= MAX_NATIVE_MODEL:
        raise ValueError("Selected speech qualification profile exceeds file budget")
    return model


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def _open_regular(path, maximum):
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= maximum:
            raise ValueError("Invalid bounded regular artifact")
        yield fd, info
        if _stamp(os.fstat(fd)) != _stamp(info):
            raise ValueError("Artifact changed during read")
    finally:
        os.close(fd)


def _copy_hash(fd, size, *, destination=None, cancelled=lambda: False, timeout=20):
    digest = sha256()
    deadline = monotonic() + timeout
    offset = 0
    while offset < size:
        if cancelled() or monotonic() >= deadline:
            raise InterruptedError("Artifact read interrupted")
        chunk = os.pread(fd, min(1024*1024, size-offset), offset)
        if not chunk:
            raise ValueError("Truncated artifact")
        digest.update(chunk)
        offset += len(chunk)
        if destination is not None:
            view = memoryview(chunk)
            while view:
                if cancelled() or monotonic() >= deadline:
                    raise InterruptedError("Artifact copy interrupted")
                count = os.write(destination, view)
                if count <= 0:
                    raise OSError("Artifact copy failed")
                view = view[count:]
    if os.pread(fd, 1, size) or cancelled() or monotonic() >= deadline:
        raise ValueError("Artifact grew or read interrupted")
    return digest.hexdigest()


def artifact_identity(path, maximum):
    with _open_regular(path, maximum) as (fd, info):
        return _copy_hash(fd, info.st_size), info.st_size


@contextmanager
def pin_artifact(path, expected, maximum, *, cancelled=lambda: False):
    """Pin exact bytes in a kernel-sealed fd; no pathname passed to native tools."""
    if type(expected) is not str or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected exact artifact SHA-256")
    if type(maximum) is not int or not 1 <= maximum <= MAX_NATIVE_MODEL:
        raise ValueError("Invalid artifact budget")
    snapshot = os.memfd_create("nexus-speech", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        with _open_regular(path, maximum) as (fd, info):
            if _copy_hash(fd, info.st_size, destination=snapshot,
                          cancelled=cancelled) != expected:
                raise ValueError("Artifact identity mismatch")
        seal_fd(snapshot)
        os.lseek(snapshot, 0, os.SEEK_SET)
        yield snapshot, info.st_size
    finally:
        os.close(snapshot)


def run_native(argv, *, maximum, timeout, cancelled):
    """Generated fixture subprocess with both streams bounded, no shell/stdin."""
    if (not argv or argv[0] not in (ENGINE_PATH, ESPEAK, FFMPEG)
            or type(maximum) is not int or not 1 <= maximum <= MAX_PCM
            or type(timeout) is not int or not 1 <= timeout <= 45):
        raise ValueError("Invalid speech tool budget")
    if cancelled():
        raise InterruptedError("Speech fixture cancelled")
    process = subprocess.Popen(argv, cwd="/tmp", env=ENV, close_fds=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    deadline = monotonic() + timeout
    output, diagnostics = bytearray(), bytearray()
    finished = False
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, (output, maximum))
            selector.register(process.stderr, selectors.EVENT_READ, (diagnostics, DIAGNOSTICS))
            while selector.get_map() or process.poll() is None:
                if cancelled():
                    raise InterruptedError("Speech fixture cancelled")
                remaining = deadline-monotonic()
                if remaining <= 0:
                    raise TimeoutError("Speech tool deadline exceeded")
                if not selector.get_map():
                    try:
                        process.wait(timeout=min(.05, remaining))
                    except subprocess.TimeoutExpired:
                        pass
                    continue
                for key, _ in selector.select(min(.05, remaining)):
                    chunk = os.read(key.fd, 8192)
                    if not chunk:
                        selector.unregister(key.fileobj)
                    else:
                        buffer, limit = key.data
                        if len(buffer)+len(chunk) > limit:
                            raise ValueError("Speech tool output budget exceeded")
                        buffer.extend(chunk)
            if cancelled():
                raise InterruptedError("Speech fixture cancelled")
            if process.returncode != 0:
                raise RuntimeError("Speech tool exited unsuccessfully")
            finished = True
            return bytes(output)
    finally:
        if not finished:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=2)
        process.stdout.close()
        process.stderr.close()


def _bounded_bytes(path, maximum):
    with _open_regular(path, maximum) as (fd, info):
        data = bytearray()
        while len(data) < info.st_size:
            chunk = os.read(fd, min(65536, info.st_size-len(data)))
            if not chunk:
                raise ValueError("Truncated output file")
            data.extend(chunk)
        if os.read(fd, 1):
            raise ValueError("Output file grew")
        return bytes(data)


def _words(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return re.findall(r"[^\W_]+", normalized, re.UNICODE)


def word_distance(expected, actual):
    """Word edit count; punctuation/case ignored, accents remain meaningful."""
    reference, hypothesis = _words(expected), _words(actual)
    if not reference or len(reference) > 128 or len(hypothesis) > 256:
        raise ValueError("Invalid fixture word budget")
    previous = list(range(len(reference)+1))
    for i, word in enumerate(hypothesis, 1):
        current = [i]
        for j, ref in enumerate(reference, 1):
            current.append(min(current[-1]+1, previous[j]+1,
                               previous[j-1]+(word != ref)))
        previous = current
    return previous[-1], len(reference)


@dataclass(frozen=True)
class FixtureEvidence:
    language: str  # expected language of the authored fixture
    detected_language: str
    samples: int
    cues: int
    word_errors: int
    reference_words: int
    pcm_sha256: str
    wav_sha256: str
    native_output_sha256: str
    subtitle_sha256: str
    wall_seconds: float
    review_required: bool = True
    production_qualified: bool = False
    requested_language: str = "auto"

    @property
    def language_match(self):
        return self.language == self.detected_language

    @property
    def word_error_gate(self):
        return (self.reference_words > 0 and
                self.word_errors * 100 <= self.reference_words * MAX_WORD_ERROR_PERCENT)

    @property
    def quality_passed(self):
        return (self.requested_language == "auto" and self.language_match
                and self.word_error_gate)

    @property
    def known_pt_passed(self):
        """Only the explicit Portuguese fixture gate, never language identification."""
        return (self.requested_language == "pt" and self.language == "pt"
                and self.detected_language == "pt" and self.word_error_gate)


class SpeechQualityError(ValueError):
    """Structurally valid synthetic results failed an unchanged quality gate."""


def score_words(candidate, reference):
    actual = " ".join(cue.text for cue in parse_srt(candidate.subtitle))
    return word_distance(reference, actual)


def check_quality(candidate, expected_language, reference):
    if candidate.requested_language != "auto":
        raise SpeechQualityError("Forced language cannot qualify automatic language detection")
    if candidate.language_claim != expected_language:
        raise SpeechQualityError("Synthetic fixture language mismatch")
    errors, count = score_words(candidate, reference)
    # A conservative initial gate on two authored, clean synthetic phrases.
    # Not an accuracy estimate for real recordings or a semantic review.
    if errors * 100 > count * MAX_WORD_ERROR_PERCENT:
        raise SpeechQualityError("Synthetic fixture exceeded word error gate")
    return errors, count


def _tool_identities(profile):
    if (artifact_identity(ENGINE_PATH, MAX_ENGINE)[0] != profile.engine_sha256
            or artifact_identity(MODEL_PATH, MAX_NATIVE_MODEL) !=
            (profile.model_sha256, profile.model_bytes)):
        raise ValueError("Mounted engine/model identity mismatch")
    return artifact_identity(ESPEAK, MAX_ENGINE)[0], artifact_identity(FFMPEG, MAX_ENGINE)[0]


def _synthesize_pcm(source, voice, reference, *, cancelled, utf8=False):
    encoding = ("-b", "1") if utf8 else ()
    run_native((ESPEAK, "-v", voice, "-s", "145", *encoding, "-w", str(source),
                reference), maximum=4096, timeout=10, cancelled=cancelled)
    source_identity = artifact_identity(source, MAX_WAV)
    pcm = run_native((FFMPEG, "-hide_banner", "-nostdin", "-v", "error",
                      "-xerror", "-protocol_whitelist", "file,pipe",
                      "-f", "wav", "-i", str(source), "-map", "0:a:0",
                      "-ac", "1", "-ar", "16000", "-threads", "1",
                      "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"),
                     maximum=MAX_PCM, timeout=10, cancelled=cancelled)
    # Exactly the original fixture's leading/trailing padding.
    pcm = bytes(8000) + pcm + bytes(48000)
    digest = sha256(pcm).hexdigest()
    audio = prepare_audio(pcm, expected_sha256=digest)
    if artifact_identity(source, MAX_WAV) != source_identity:
        raise ValueError("Generated source changed during synthesis")
    return pcm, audio, source_identity


def _run_fixture(profile, fixture, identities, *, cancelled, forced_pt=False):
    language, voice, reference = fixture
    if forced_pt and fixture not in tuple(item for _, item in KNOWN_PT_FIXTURES):
        raise ValueError("Forced language permitted only for fixed Portuguese fixtures")
    wav_path = Path(AUDIO_PATH)
    output = Path(OUTPUT_PREFIX + ".json")
    source = Path(SOURCE_WAV)
    if any(p.exists() or p.is_symlink() for p in (wav_path, output, source)):
        raise ValueError("Unexpected existing fixture file")
    try:
        start = monotonic()
        pcm, audio, source_identity = _synthesize_pcm(source, voice, reference,
                                                        cancelled=cancelled)
        with wav_path.open("xb") as stream:
            stream.write(audio.wav)
        wav_path.chmod(0o400)
        argv = diagnostic_pt_argv(profile) if forced_pt else candidate_argv(profile)
        run_native(argv, maximum=MAX_JSON, timeout=40, cancelled=cancelled)
        raw = _bounded_bytes(output, MAX_JSON)
        accept = accept_forced_pt_diagnostic if forced_pt else accept_candidate
        candidate = accept(pcm, raw, expected_sha256=audio.pcm_sha256,
                           profile=profile, exit_code=0)
        errors, words = score_words(candidate, reference)
        if (artifact_identity(source, MAX_WAV) != source_identity
                or artifact_identity(wav_path, MAX_WAV)[0] != audio.wav_sha256
                or _tool_identities(profile) != identities or cancelled()):
            raise ValueError("Speech fixture identity changed or cancelled")
        return FixtureEvidence(language, candidate.language_claim,
                               candidate.samples, candidate.cue_count,
                               errors, words, audio.pcm_sha256, audio.wav_sha256,
                               candidate.native_output_sha256, candidate.subtitle_sha256,
                               round(monotonic()-start, 3), requested_language=candidate.requested_language)
    finally:
        for path in (wav_path, output, source):
            path.unlink(missing_ok=True)


def qualify_speech(profile: SpeechProfile, *, cancelled, report=lambda evidence: None):
    """Run both fixed automatic fixtures; report valid evidence, then fail closed."""
    identities = _tool_identities(profile)
    results = []
    for fixture in FIXTURES:
        evidence = _run_fixture(profile, fixture, identities, cancelled=cancelled)
        results.append(evidence)
        report(evidence)
        if cancelled():
            raise InterruptedError("Speech fixture cancelled")
    if not all(item.quality_passed for item in results):
        raise SpeechQualityError("One or more synthetic fixtures failed the unchanged language/word error gate")
    return tuple(results)


def qualify_known_portuguese(profile: SpeechProfile, *, cancelled,
                             report=lambda fixture_id, evidence: None):
    """Separate two-fixture gate for already explicitly known Portuguese.

    Neither passing this gate nor a correct forced language claim is
    evidence of automatic language detection or production authority.
    """
    identities = _tool_identities(profile)
    results = []
    for fixture_id, fixture in KNOWN_PT_FIXTURES:
        evidence = _run_fixture(profile, fixture, identities, cancelled=cancelled, forced_pt=True)
        if evidence.requested_language != "pt" or evidence.quality_passed:
            raise ValueError("Unexpected automatic evidence in known-language qualification")
        results.append(evidence)
        report(fixture_id, evidence)
        if cancelled():
            raise InterruptedError("Known-language fixture cancelled")
    if not all(item.known_pt_passed for item in results):
        raise SpeechQualityError("One or more known-Portuguese fixtures exceeded the unchanged word error gate")
    return tuple(results)


@dataclass(frozen=True)
class PortugueseDiagnostic:
    forced: FixtureEvidence
    explicit_utf8_pcm_sha256: str
    explicit_utf8_samples: int
    utf8_matches_original: bool
    auto_language_qualified: bool = False
    production_qualified: bool = False


def diagnose_portuguese(profile: SpeechProfile, *, cancelled):
    """One forced-PT inference and encoding comparison; never qualification."""
    identities = _tool_identities(profile)
    forced = _run_fixture(profile, FIXTURES[1], identities,
                          cancelled=cancelled, forced_pt=True)
    if forced.requested_language != "pt" or forced.quality_passed:
        raise ValueError("Unexpected forced diagnostic evidence")
    # No second inference: check whether explicit UTF-8 changes the source.
    source = Path(SOURCE_WAV)
    if source.exists() or source.is_symlink():
        raise ValueError("Unexpected existing diagnostic file")
    try:
        _, voice, reference = FIXTURES[1]
        _, audio, _ = _synthesize_pcm(source, voice, reference,
                                      cancelled=cancelled, utf8=True)
        if _tool_identities(profile) != identities or cancelled():
            raise ValueError("Diagnostic artifact changed or cancelled")
        diagnostic = PortugueseDiagnostic(
            forced, audio.pcm_sha256, audio.samples,
            audio.pcm_sha256 == forced.pcm_sha256)
    finally:
        source.unlink(missing_ok=True)
    return diagnostic
