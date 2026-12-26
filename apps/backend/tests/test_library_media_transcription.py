import copy
import hashlib
import io
import json
import unittest
import wave

from nexus.library_media_subtitles import parse_srt
from nexus.library_media_transcription import (
    SpeechProfile, MAX_PCM, MAX_JSON, MAX_MODEL, MODEL_PATH,
    prepare_audio, candidate_argv, accept_candidate, diagnostic_pt_argv,
    accept_forced_pt_diagnostic,
)

PCM = b"\x01\x00" * 32000
DIGEST = hashlib.sha256(PCM).hexdigest()
PROFILE = SpeechProfile("a"*64, "b"*64, 1000, "tiny")


def fixture():
    dims = {"ctx": 1, "state": 1, "head": 1, "layer": 1}
    return {
        "systeminfo": "synthetic test metadata",
        "model": {"type": "tiny", "multilingual": True, "vocab": 50000,
                  "audio": dims.copy(), "text": dims.copy(), "mels": 80, "ftype": 1},
        "params": {"model": MODEL_PATH, "language": "auto", "translate": False},
        "result": {"language": "en"},
        "transcription": [
            {"timestamps": {"from": "00:00:00,000", "to": "00:00:01,000"},
             "offsets": {"from": 0, "to": 1000}, "text": "A quiet room."},
            {"timestamps": {"from": "00:00:01,000", "to": "00:00:02,000"},
             "offsets": {"from": 1000, "to": 2000}, "text": "A new day."},
        ],
    }


def accept(data=None, *, raw=None, pcm=PCM, digest=DIGEST, exit_code=0,
           profile=PROFILE):
    if raw is None:
        raw = json.dumps(fixture() if data is None else data).encode()
    return accept_candidate(pcm, raw, expected_sha256=digest,
                            profile=profile, exit_code=exit_code)


class SpeechTests(unittest.TestCase):
    def test_wav_exact(self):
        audio = prepare_audio(PCM, expected_sha256=DIGEST)
        with wave.open(io.BytesIO(audio.wav), "rb") as file:
            self.assertEqual((file.getnchannels(), file.getsampwidth(),
                              file.getframerate(), file.getnframes()), (1, 2, 16000, 32000))
            self.assertEqual(file.readframes(32000), PCM)
        self.assertEqual(audio.wav_sha256, hashlib.sha256(audio.wav).hexdigest())

    def test_audio_reject(self):
        for payload in (b"", b"x", bytes(32000), b"x"*(MAX_PCM+2), bytearray(PCM)):
            with self.subTest(payload_type=type(payload), size=len(payload)):
                with self.assertRaises(ValueError):
                    prepare_audio(payload, expected_sha256=hashlib.sha256(payload).hexdigest())
        with self.assertRaises(ValueError):
            prepare_audio(PCM, expected_sha256="0"*64)

    def test_profile_and_fixed_command(self):
        argv = candidate_argv(PROFILE)
        self.assertEqual(argv, ("/engine/whisper-cli", "-m", MODEL_PATH, "-f",
                                "/input/audio.wav", "-l", "auto", "-ng", "-t",
                                "2", "-p", "1", "-oj", "-of", "/output/transcript"))
        for values in (("x", "b"*64, 1, "tiny", 1),
                       ("a"*64, "b"*64, True, "tiny", 1),
                       ("a"*64, "b"*64, MAX_MODEL+1, "tiny", 1),
                       ("a"*64, "b"*64, 1, "large", 1),
                       ("a"*64, "b"*64, 1, "base", 5)):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    SpeechProfile(*values)

    def test_exact_candidate(self):
        raw = json.dumps(fixture()).encode()
        candidate = accept(raw=raw)
        self.assertEqual(candidate, accept(raw=raw))
        self.assertEqual(candidate.pcm_sha256, DIGEST)
        self.assertEqual(candidate.engine_sha256_claim, PROFILE.engine_sha256)
        self.assertEqual(candidate.model_sha256_claim, PROFILE.model_sha256)
        self.assertEqual(candidate.native_output_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(candidate.subtitle_sha256, hashlib.sha256(candidate.subtitle).hexdigest())
        self.assertEqual(candidate.language_claim, "en")
        self.assertEqual([(c.start_ms, c.end_ms, c.text) for c in parse_srt(candidate.subtitle)],
                         [(0, 1000, "A quiet room."), (1000, 2000, "A new day.")])
        self.assertTrue(candidate.review_required)
        self.assertFalse(candidate.production_qualified)
        self.assertNotIn("quiet room", repr(candidate))

    def test_forced_portuguese_is_separate_from_automatic_contract(self):
        auto = candidate_argv(PROFILE)
        forced = diagnostic_pt_argv(PROFILE)
        index = auto.index("-l") + 1
        self.assertEqual(forced, auto[:index] + ("pt",) + auto[index+1:])
        data = fixture()
        data["params"]["language"] = "pt"
        data["result"]["language"] = "pt"
        raw = json.dumps(data).encode()
        result = accept_forced_pt_diagnostic(PCM, raw, expected_sha256=DIGEST,
                                              profile=PROFILE, exit_code=0)
        self.assertEqual(result.requested_language, "pt")
        self.assertFalse(result.production_qualified)
        with self.assertRaises(ValueError):
            accept(data)
        for requested, reported in (("auto", "pt"), ("pt", "es")):
            data["params"]["language"] = requested
            data["result"]["language"] = reported
            with self.assertRaises(ValueError):
                accept_forced_pt_diagnostic(PCM, json.dumps(data).encode(),
                                             expected_sha256=DIGEST, profile=PROFILE, exit_code=0)
        self.assertEqual(accept().requested_language, "auto")

    def test_base_metadata_matches_only_explicit_base_profile(self):
        base = SpeechProfile("a"*64, "b"*64, 81768585, "base")
        data = fixture()
        data["model"]["type"] = "base"
        candidate = accept(data, profile=base)
        self.assertEqual(candidate.model_type_claim, "base")
        self.assertEqual(candidate_argv(base), candidate_argv(PROFILE))
        self.assertFalse(candidate.production_qualified)
        with self.assertRaises(ValueError):
            accept(data, profile=PROFILE)
        with self.assertRaises(ValueError):
            accept(fixture(), profile=base)

    def test_reject_invalid_json_or_exit(self):
        for raw in (b"", b"{", b'{"a":0,"a":1}', b"\xff", b"x"*(MAX_JSON+1),
                    b"["*2000+b"]"*2000):
            with self.subTest(size=len(raw)):
                with self.assertRaises(ValueError):
                    accept(raw=raw)
        for exit_code in (1, -9, False):
            with self.subTest(exit_code=exit_code):
                with self.assertRaises(ValueError):
                    accept(exit_code=exit_code)

    def test_reject_schema_and_claims(self):
        for section, key, value in (
            ("model", "multilingual", False), ("model", "type", "large"),
            ("model", "vocab", True), ("params", "translate", True),
            ("params", "model", "/other"), ("params", "language", "en"),
            ("result", "language", "und"), ("result", "language", "EN"),
            ("result", "confidence", 1),
        ):
            with self.subTest(section=section, key=key, value=value):
                data = fixture()
                data[section][key] = value
                with self.assertRaises(ValueError):
                    accept(data)

    def test_reject_timing_and_text(self):
        for section, key, value in (
            ("offsets", "from", 1), ("offsets", "to", 2010),
            ("offsets", "from", True), ("timestamps", "from", "00:00:00,010"),
            (None, "text", "<b>text</b>"), (None, "text", "   "),
            (None, "text", "\ud800"), (None, "tokens", []),
        ):
            with self.subTest(section=section, key=key, value=repr(value)):
                data = fixture()
                segment = data["transcription"][0]
                (segment if section is None else segment[section])[key] = value
                with self.assertRaises(ValueError):
                    accept(data)
        data = fixture()
        data["transcription"][1] = copy.deepcopy(data["transcription"][0])
        with self.assertRaises(ValueError):
            accept(data)

    def test_inconclusive_empty_and_excessive(self):
        for segments in ([], [fixture()["transcription"][0]]*257):
            data = fixture()
            data["transcription"] = segments
            with self.assertRaises(ValueError):
                accept(data)

    def test_no_silence_or_wrong_identity_despite_valid_output(self):
        silent = bytes(len(PCM))
        with self.assertRaises(ValueError):
            accept(pcm=silent, digest=hashlib.sha256(silent).hexdigest())
        with self.assertRaises(ValueError):
            accept(digest="0"*64)
