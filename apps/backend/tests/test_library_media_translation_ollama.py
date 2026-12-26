import hashlib
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from nexus import library_media_translation_ollama as o
from nexus import library_media_translation as t

SOURCE = b"1\n00:00:01,000 --> 00:00:03,000\nRead the book.\n"
PROFILE = t.TranslationProfile("a"*64, o.MODEL_ID_PREFIX+"b"*52)
KW = dict(expected_source_sha256=hashlib.sha256(SOURCE).hexdigest(),
          source_language_claim="en", glossary=(t.GlossaryTerm("book", "livro"),),
          profile=PROFILE)
GOOD = {"model": o.MODEL, "response": '{"translations":[{"index":1,"text":"Leia o livro."}]}',
        "done": True, "done_reason": "stop", "prompt_eval_count": 120, "eval_count": 25}


def accept(data, **kw):
    args = dict(KW, expected_wire_sha256=o.prepare(SOURCE, **KW).wire_sha256, status=200)
    args.update(kw)
    return o.accept(SOURCE, json.dumps(data).encode(), **args)


class OllamaContractTests(unittest.TestCase):
    def test_bound_request_and_review(self):
        request = o.prepare(SOURCE, **KW)
        body = json.loads(request.body)
        self.assertEqual(body["model"], o.MODEL)
        self.assertEqual(body["options"]["num_gpu"], 0)
        self.assertIs(body["stream"], False)
        self.assertIs(body["think"], False)
        self.assertEqual(body["keep_alive"], 0)
        self.assertEqual(body["format"]["properties"]["translations"]["maxItems"], 1)
        self.assertNotIn("Read the book", repr(request))
        result = accept(GOOD)
        self.assertEqual(result.wire_sha256, request.wire_sha256)
        self.assertTrue(result.candidate.review_required)
        self.assertFalse(result.production_qualified)
        self.assertEqual(result.candidate.review[0].translated_text, "Leia o livro.")

    def test_reject_incomplete_or_unexpected(self):
        for changes in ({"done": False}, {"done_reason": "length"}, {"model": "other"},
                        {"thinking": "reasoning"}, {"eval_count": 513},
                        {"prompt_eval_count": True}, {"tool_calls": []},
                        {"context": [False]}, {"total_duration": -1},
                        {"response": '{"translations":[]}'}, {"response": "<bad>"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                accept(dict(GOOD, **changes))
        for changes in ({"status": 302}, {"status": True}, {"expected_wire_sha256": "f"*64},
                        {"glossary": ()}, {"profile": t.TranslationProfile("c"*64, PROFILE.model_sha256_claim)}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                accept(GOOD, **changes)
        with self.assertRaises(ValueError):
            o.prepare(SOURCE, **dict(KW, profile=t.TranslationProfile("a"*64, "c"*64)))

    def test_discovery_filters_only_observed_candidate(self):
        path = Path(__file__).resolve().parents[3]/"scripts/qualify_library_media_translation.py"
        spec = importlib.util.spec_from_file_location("translation_discovery", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        row = {"name": o.MODEL, "digest": PROFILE.model_sha256_claim, "size": 2500000000}
        record = module.selected_model({"models": [row, {"name": "private-other"}]})
        self.assertEqual(record["manifest_digest_claim"], PROFILE.model_sha256_claim)
        self.assertNotIn("private-other", str(record))
        for tags in ({"models": []}, {"models": [row, row]},
                     {"models": [dict(row, digest="a"*64)]}):
            with self.assertRaises(ValueError):
                module.selected_model(tags)
        with patch.object(module.http.client, "HTTPConnection", side_effect=AssertionError("network")):
            with self.assertRaises(ValueError):
                module.read_metadata(80, "/api/tags")
            with self.assertRaises(ValueError):
                module.read_metadata(11434, "/api/generate")


if __name__ == "__main__":
    unittest.main()
