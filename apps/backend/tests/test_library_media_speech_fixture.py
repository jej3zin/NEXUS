import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from nexus import library_media_speech_fixture as speech
from nexus.library_media_subtitles import Cue, render_srt
from nexus.library_scanner_seals import is_sealed


class SpeechFixtureTests(unittest.TestCase):
    def test_pin_exact_snapshot_and_source_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"model.bin"
            original = b"synthetic model bytes"
            path.write_bytes(original)
            digest = hashlib.sha256(original).hexdigest()
            self.assertEqual(speech.artifact_identity(path, 1024), (digest, len(original)))
            with speech.pin_artifact(path, digest, 1024) as (fd, size):
                self.assertTrue(is_sealed(fd))
                self.assertEqual(size, len(original))
                self.assertEqual(os.pread(fd, size, 0), original)
                with self.assertRaises(OSError):
                    os.pwrite(fd, b"x", 0)
                path.write_bytes(b"changed source")
                self.assertEqual(os.pread(fd, size, 0), original)
            with self.assertRaises(OSError):
                os.fstat(fd)
            self.assertEqual(path.read_bytes(), b"changed source")

    def test_pin_rejects_wrong_hash_and_bad_file_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/"model.bin"
            path.write_bytes(b"fixture")
            link = root/"link"
            link.symlink_to(path)
            fifo = root/"fifo"
            os.mkfifo(fifo)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            for obj, expected, cap in (
                (path, "a"*64, 1024), (path, digest, 1),
                (path, "wrong", 1024), (root, digest, 1024),
                (link, digest, 1024), (fifo, digest, 1024),
            ):
                with self.subTest(obj=obj.name, cap=cap):
                    with self.assertRaises((ValueError, OSError)):
                        with speech.pin_artifact(obj, expected, cap):
                            self.fail("Unexpected pinned artifact")
            self.assertEqual(path.read_bytes(), b"fixture")

    def test_pin_cancellation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"model.bin"
            path.write_bytes(b"fixture")
            with self.assertRaises(InterruptedError):
                with speech.pin_artifact(path, hashlib.sha256(b"fixture").hexdigest(),
                                         1024, cancelled=lambda: True):
                    self.fail("Unexpected pin")

    def test_bounded_json_output_file_rejects_links_and_growth_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"output"
            path.write_bytes(b"test")
            self.assertEqual(speech._bounded_bytes(path, 4), b"test")
            with self.assertRaises(ValueError):
                speech._bounded_bytes(path, 3)
            link = Path(tmp)/"link"
            link.symlink_to(path)
            with self.assertRaises(OSError):
                speech._bounded_bytes(link, 4)

    def test_word_distance(self):
        for expected, actual, answer in (
            ("O dia está claro.", "O DIA está claro!", (0, 4)),
            ("a b c", "a c", (1, 3)),
            ("a b c", "a x c", (1, 3)),
            ("a b c", "a b c d", (1, 3)),
            ("a b c", "", (3, 3)),
            ("céu azul", "ceu azul", (1, 2)),
        ):
            with self.subTest(expected=expected, actual=actual):
                self.assertEqual(speech.word_distance(expected, actual), answer)
        with self.assertRaises(ValueError):
            speech.word_distance("", "text")

    def test_quality_gate(self):
        from types import SimpleNamespace
        for language, _, reference in speech.FIXTURES:
            subtitle = render_srt((Cue(1, 0, 1000, reference),))
            good = SimpleNamespace(language_claim=language, subtitle=subtitle)
            self.assertEqual(speech.check_quality(good, language, reference)[0], 0)
            wrong = SimpleNamespace(language_claim="xx", subtitle=subtitle)
            with self.assertRaises(ValueError):
                speech.check_quality(wrong, language, reference)
            bad = SimpleNamespace(language_claim=language,
                                  subtitle=render_srt((Cue(1, 0, 1000, "wrong"),)))
            with self.assertRaises(ValueError):
                speech.check_quality(bad, language, reference)

    def test_native_stream_limits_timeout_failure_and_cancel(self):
        actual_popen = subprocess.Popen
        scenarios = (
            ("import os; os.write(1,b'x'*5000)", ValueError, False),
            ("import os; os.write(2,b'x'*200000)", ValueError, False),
            ("raise SystemExit(3)", RuntimeError, False),
            ("import time; time.sleep(5)", TimeoutError, False),
            ("import time; time.sleep(5)", InterruptedError, True),
        )
        for code, error, cancel in scenarios:
            children = []
            def launch(argv, **kwargs):
                child = actual_popen((sys.executable, "-c", code), **kwargs)
                children.append(child)
                return child
            started = time.monotonic()
            with self.subTest(error=error), patch.object(speech.subprocess, "Popen", side_effect=launch):
                with self.assertRaises(error):
                    speech.run_native((speech.ESPEAK,), maximum=1024, timeout=1,
                                      cancelled=lambda: cancel and time.monotonic()-started > .05)
            self.assertEqual(len(children), 1)
            self.assertIsNotNone(children[0].returncode)

    def test_mocked_pipeline_binds_both_fixtures_and_cleans_paths(self):
        # Native output is substituted: this verifies orchestration only.
        from nexus.library_media_transcription import SpeechProfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            names = {key: str(root/name) for key, name in (
                ("ENGINE_PATH", "engine"), ("MODEL_PATH", "model"),
                ("ESPEAK", "espeak"), ("FFMPEG", "ffmpeg"),
                ("SOURCE_WAV", "speech.wav"), ("AUDIO_PATH", "audio.wav"),
                ("OUTPUT_PREFIX", "transcript"),
            )}
            for key in ("ENGINE_PATH", "MODEL_PATH", "ESPEAK", "FFMPEG"):
                Path(names[key]).write_bytes(key.encode())
            profile = SpeechProfile(hashlib.sha256(b"ENGINE_PATH").hexdigest(),
                                    hashlib.sha256(b"MODEL_PATH").hexdigest(),
                                    len(b"MODEL_PATH"), "tiny")
            heard = []
            def run(argv, **kwargs):
                if argv[0] == names["ESPEAK"]:
                    heard.append(argv[-1])
                    Path(names["SOURCE_WAV"]).write_bytes(b"synthetic wav")
                    return b""
                if argv[0] == names["FFMPEG"]:
                    return b"\x01\x00" * 32000
                self.assertEqual(argv[0], "/engine/whisper-cli")
                language = speech.FIXTURES[len(heard)-1][0]
                dims = {"ctx": 1, "state": 1, "head": 1, "layer": 1}
                native = {
                    "systeminfo": "mock",
                    "model": {"type": "tiny", "multilingual": True, "vocab": 1,
                              "audio": dims, "text": dims, "mels": 80, "ftype": 1},
                    "params": {"model": "/model/model.bin", "language": "auto", "translate": False},
                    "result": {"language": language},
                    "transcription": [{"timestamps": {"from": "00:00:00,000", "to": "00:00:02,000"},
                                       "offsets": {"from": 0, "to": 2000}, "text": heard[-1]}],
                }
                Path(names["OUTPUT_PREFIX"]+".json").write_text(json.dumps(native))
                return b""
            with patch.multiple(speech, **names), patch.object(speech, "run_native", side_effect=run):
                results = list(speech.qualify_speech(profile, cancelled=lambda: False))
            self.assertEqual([item.language for item in results], ["en", "pt"])
            self.assertTrue(all(item.word_errors == 0 and item.review_required
                                and not item.production_qualified for item in results))
            for name in (names["SOURCE_WAV"], names["AUDIO_PATH"], names["OUTPUT_PREFIX"]+".json"):
                self.assertFalse(Path(name).exists())

    def test_no_launch_before_cancel_or_invalid_tool(self):
        with patch.object(speech.subprocess, "Popen", side_effect=AssertionError("unexpected launch")):
            with self.assertRaises(InterruptedError):
                speech.run_native((speech.ESPEAK,), maximum=1024, timeout=1,
                                  cancelled=lambda: True)
            with self.assertRaises(ValueError):
                speech.run_native(("/bin/sh",), maximum=1024, timeout=1,
                                  cancelled=lambda: False)


if __name__ == "__main__":
    unittest.main()
