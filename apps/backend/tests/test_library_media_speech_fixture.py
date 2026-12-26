import hashlib
import importlib.util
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
    def test_exact_model_profiles_do_not_cross_bind(self):
        tiny = "be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21"
        base = "c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9"
        self.assertEqual(speech.qualification_model("tiny", tiny, size=77691713).model_type, "tiny")
        selected = speech.qualification_model("base-q8_0", base, size=81768585)
        self.assertEqual(selected.model_type, "base")
        self.assertEqual(selected.sha256, base)
        self.assertLess(selected.size, speech.MAX_NATIVE_MODEL)
        for name, digest, size in (
            ("tiny", base, 81768585), ("base-q8_0", tiny, 77691713),
            ("base-q8_0", base, 81768584), ("base-q8_0", base, True),
            ("base", base, 81768585), ("base-q8_0", "f"*64, 81768585),
        ):
            with self.subTest(profile=name), self.assertRaises(ValueError):
                speech.qualification_model(name, digest, size=size)

    def test_profile_forwarded_to_isolated_worker(self):
        script = Path(__file__).resolve().parents[3]/"scripts/qualify_library_media_speech_native.py"
        spec = importlib.util.spec_from_file_location("speech_native_transport_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        digest = "c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9"
        with patch.object(module.os, "readlink", return_value="net:[123]"),                 patch.object(module.os.path, "exists", return_value=False):
            argv = module.sandbox_command("/tmp/nexus-speech-host-test/private.txt",
                                          10, 11, "a"*64, digest, 81768585, "base-q8_0", True)
        worker = argv[argv.index("--")+1:]
        self.assertEqual(worker[worker.index("--model-profile")+1], "base-q8_0")
        self.assertEqual(worker[worker.index("--model-sha256")+1], digest)
        self.assertEqual(worker[worker.index("--model-bytes")+1], "81768585")
        self.assertIn("--diagnose-pt", worker)
        self.assertIn("--unshare-all", argv)
        self.assertIn("--ro-bind-data", argv)
        with patch.object(module.os, "readlink", return_value="net:[123]"), patch.object(module.os.path, "exists", return_value=False):
            known = module.sandbox_command("/tmp/nexus-speech-host-test/private.txt",
                                           10, 11, "a"*64, digest, 81768585,
                                           "base-q8_0", False, True)
            with self.assertRaises(RuntimeError):
                module.sandbox_command("/tmp/nexus-speech-host-test/private.txt",
                                       10, 11, "a"*64, digest, 81768585,
                                       "base-q8_0", True, True)
        self.assertIn("--qualify-known-pt", known)
        self.assertNotIn("--diagnose-pt", known)
        self.assertNotIn("--qualify-known-pt", argv)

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
            good = SimpleNamespace(language_claim=language, subtitle=subtitle, requested_language="auto")
            self.assertEqual(speech.check_quality(good, language, reference)[0], 0)
            wrong = SimpleNamespace(language_claim="xx", subtitle=subtitle, requested_language="auto")
            with self.assertRaises(ValueError):
                speech.check_quality(wrong, language, reference)
            bad = SimpleNamespace(language_claim=language, requested_language="auto",
                                  subtitle=render_srt((Cue(1, 0, 1000, "wrong"),)))
            with self.assertRaises(ValueError):
                speech.check_quality(bad, language, reference)
            forced = SimpleNamespace(language_claim=language, subtitle=subtitle, requested_language="pt")
            with self.assertRaises(speech.SpeechQualityError):
                speech.check_quality(forced, language, reference)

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
            syntheses = []
            native_modes = []
            mismatches = {}
            variant = {"different_utf8": False}
            def run(argv, **kwargs):
                if argv[0] == names["ESPEAK"]:
                    heard.append(argv[-1])
                    syntheses.append(argv)
                    Path(names["SOURCE_WAV"]).write_bytes(b"synthetic wav")
                    return b""
                if argv[0] == names["FFMPEG"]:
                    sample = b"\x02\x00" if variant["different_utf8"] and "-b" in syntheses[-1] else b"\x01\x00"
                    return sample * 32000
                self.assertEqual(argv[0], "/engine/whisper-cli")
                mode = argv[argv.index("-l")+1]
                native_modes.append(mode)
                language = "pt" if mode == "pt" else speech.FIXTURES[len(heard)-1][0]
                detected, text = mismatches.get(language, (language, heard[-1]))
                dims = {"ctx": 1, "state": 1, "head": 1, "layer": 1}
                native = {
                    "systeminfo": "mock",
                    "model": {"type": "tiny", "multilingual": True, "vocab": 1,
                              "audio": dims, "text": dims, "mels": 80, "ftype": 1},
                    "params": {"model": "/model/model.bin", "language": mode, "translate": False},
                    "result": {"language": detected},
                    "transcription": [{"timestamps": {"from": "00:00:00,000", "to": "00:00:02,000"},
                                       "offsets": {"from": 0, "to": 2000}, "text": text}],
                }
                Path(names["OUTPUT_PREFIX"]+".json").write_text(json.dumps(native))
                return b""
            scratch = (names["SOURCE_WAV"], names["AUDIO_PATH"], names["OUTPUT_PREFIX"]+".json")
            reported = []
            def report(item):
                self.assertTrue(all(not Path(name).exists() for name in scratch))
                reported.append(item)
            with patch.multiple(speech, **names), patch.object(speech, "run_native", side_effect=run):
                results = speech.qualify_speech(profile, cancelled=lambda: False, report=report)
                self.assertEqual(tuple(reported), results)
                self.assertEqual([item.language for item in results], ["en", "pt"])
                self.assertTrue(all(item.language_match and item.word_error_gate
                                    and item.quality_passed and item.word_errors == 0
                                    and item.review_required and not item.production_qualified
                                    for item in results))
                # A wrong language with perfect words must still fail; a
                # correct language with poor words must independently fail.
                heard.clear()
                reported.clear()
                mismatches.update(en=("es", speech.FIXTURES[0][2]), pt=("pt", "wrong"))
                with self.assertRaises(speech.SpeechQualityError):
                    speech.qualify_speech(profile, cancelled=lambda: False, report=report)
                self.assertEqual([item.language for item in reported], ["en", "pt"])
                self.assertEqual([item.detected_language for item in reported], ["es", "pt"])
                self.assertEqual([(item.language_match, item.word_error_gate, item.quality_passed)
                                  for item in reported], [(False, True, False), (True, False, False)])
                # Diagnostic: same original Portuguese PCM, one forced inference,
                # independently synthesize with explicit UTF-8 without another ASR run.
                for different in (False, True):
                    heard.clear()
                    syntheses.clear()
                    native_modes.clear()
                    mismatches.clear()
                    variant["different_utf8"] = different
                    diagnostic = speech.diagnose_portuguese(profile, cancelled=lambda: False)
                    self.assertEqual(heard, [speech.FIXTURES[1][2]]*2)
                    self.assertEqual(native_modes, ["pt"])
                    self.assertNotIn("-b", syntheses[0])
                    self.assertEqual(syntheses[1][syntheses[1].index("-b")+1], "1")
                    self.assertEqual(diagnostic.utf8_matches_original, not different)
                    self.assertEqual(diagnostic.forced.word_errors, 0)
                    self.assertTrue(diagnostic.forced.word_error_gate)
                    self.assertFalse(diagnostic.forced.quality_passed)
                    self.assertFalse(diagnostic.auto_language_qualified)
                    self.assertFalse(diagnostic.production_qualified)

                # A separate known-language qualification must run both fixed
                # phrases, keep the original sample, and never claim auto.
                for bad in (False, True):
                    heard.clear()
                    syntheses.clear()
                    native_modes.clear()
                    mismatches.clear()
                    variant["different_utf8"] = False
                    known_reports = []
                    def report_known(name, item):
                        self.assertTrue(all(not Path(path).exists() for path in scratch))
                        known_reports.append((name, item))
                    if bad:
                        mismatches["pt"] = ("pt", "wrong")
                        with self.assertRaises(speech.SpeechQualityError):
                            speech.qualify_known_portuguese(profile, cancelled=lambda: False,
                                                            report=report_known)
                    else:
                        known = speech.qualify_known_portuguese(profile, cancelled=lambda: False,
                                                                report=report_known)
                        self.assertEqual(tuple(item for _, item in known_reports), known)
                    self.assertEqual([name for name, _ in known_reports], ["pt-original", "pt-distinct"])
                    self.assertEqual(heard, [fixture[2] for _, fixture in speech.KNOWN_PT_FIXTURES])
                    self.assertEqual(heard[0], speech.FIXTURES[1][2])
                    self.assertNotEqual(heard[0], heard[1])
                    self.assertEqual(native_modes, ["pt", "pt"])
                    self.assertTrue(all(item.known_pt_passed == (not bad)
                                        and not item.quality_passed
                                        and item.review_required and not item.production_qualified
                                        for _, item in known_reports))
                heard.clear()
                native_modes.clear()
                mismatches.clear()
                stop = []
                with self.assertRaises(InterruptedError):
                    speech.qualify_known_portuguese(profile,
                        cancelled=lambda: bool(stop),
                        report=lambda name, item: stop.append(name))
                self.assertEqual(native_modes, ["pt"])
            for name in scratch:
                self.assertFalse(Path(name).exists())

    def test_word_error_boundary_unchanged(self):
        from dataclasses import replace
        item = speech.FixtureEvidence("en", "en", 16000, 1, 35, 100,
                                      "a"*64, "b"*64, "c"*64, "d"*64, 1.0)
        self.assertTrue(item.quality_passed)
        self.assertFalse(replace(item, word_errors=36).quality_passed)
        self.assertFalse(replace(item, detected_language="pt").quality_passed)
        self.assertFalse(replace(item, reference_words=0).quality_passed)
        known = replace(item, language="pt", detected_language="pt", requested_language="pt")
        self.assertTrue(known.known_pt_passed)
        self.assertFalse(known.quality_passed)
        self.assertFalse(replace(known, word_errors=36).known_pt_passed)
        self.assertFalse(replace(known, reference_words=0).known_pt_passed)
        self.assertFalse(replace(known, detected_language="es").known_pt_passed)
        self.assertFalse(replace(known, language="en").known_pt_passed)
        self.assertFalse(replace(known, requested_language="auto").known_pt_passed)

    def test_collection_checked_even_after_native_failure(self):
        script = Path(__file__).resolve().parents[3]/"scripts/qualify_library_media_speech_native.py"
        spec = importlib.util.spec_from_file_location("speech_native_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch("builtins.print") as printed:
            with self.assertRaisesRegex(RuntimeError, "unit collected"):
                module.confirm_collection(lambda: False, lambda: False, 1)
            printed.assert_called_once_with("PASS: systemd service and cgroup collected", flush=True)
        with patch.object(module.time, "monotonic", side_effect=[0, 11]):
            with self.assertRaisesRegex(RuntimeError, "cleanup unconfirmed"):
                module.confirm_collection(lambda: True, lambda: False, 1)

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
