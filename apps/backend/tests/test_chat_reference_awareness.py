"""Fixed request-scoped reference evidence, independent of stored content."""
import unittest

from nexus.operational_capabilities import request_reference_context


class RequestReferenceAwarenessTests(unittest.TestCase):
    def test_memory_categories(self):
        for category, expected in (
            ("not_requested", "explicit memory lookup not requested"),
            ("no_excerpts", "explicit memory lookup returned no excerpts"),
            ("excerpts", "explicit memory excerpts supplied"),
        ):
            with self.subTest(category=category):
                text = request_reference_context(category, "lexical_returned", approved_excerpts=False)
                self.assertIn(expected, text)
                self.assertIn("Do not claim retrieval beyond this evidence", text)

    def test_knowledge_disabled_and_not_admitted_are_distinct(self):
        private = request_reference_context("not_requested", "private", approved_excerpts=False)
        denied = request_reference_context("not_requested", "not_admitted", approved_excerpts=False)
        self.assertIn("automatic knowledge retrieval disabled in private mode", private)
        self.assertIn("automatic knowledge retrieval not admitted", denied)

    def test_knowledge_results_qualify_bounded_outcome(self):
        empty = request_reference_context("not_requested", "lexical_returned", approved_excerpts=False)
        hit = request_reference_context("not_requested", "lexical_returned", approved_excerpts=True)
        self.assertIn("no approved knowledge excerpts supplied", empty)
        self.assertIn("approved knowledge excerpts supplied", hit)
        self.assertNotIn("no approved knowledge excerpts supplied", hit)
        self.assertNotIn("no knowledge exists", empty)

    def test_lexical_failure_may_have_semantic_excerpts(self):
        for has_excerpts in (True, False):
            with self.subTest(has_excerpts=has_excerpts):
                text = request_reference_context("not_requested", "lexical_unavailable",
                                                 approved_excerpts=has_excerpts)
                self.assertIn("lexical lookup unavailable", text)
                self.assertEqual("no approved knowledge excerpts supplied" in text, not has_excerpts)
                self.assertIn("approved knowledge excerpts supplied", text)

    def test_inconsistent_or_unknown_values_abstain_without_echo(self):
        for state, approved in (("private", True), ("not_admitted", True),
                                ("PRIVATE-ID", True), ([], False), ("lexical_returned", "PRIVATE-DATA")):
            with self.subTest(state=state, approved=approved):
                text = request_reference_context({"secret":"PRIVATE-MEMORY"}, state, approved_excerpts=approved)
                self.assertIn("memory lookup unconfirmed", text)
                self.assertIn("knowledge lookup unconfirmed", text)
                self.assertNotIn("PRIVATE-", text)

    def test_does_not_claim_completed_inference_or_training(self):
        text = request_reference_context("excerpts", "lexical_returned", approved_excerpts=True)
        self.assertNotIn("used by the model", text)
        self.assertNotIn("trained", text)
        self.assertIn("Do not claim retrieval beyond this evidence", text)


if __name__ == "__main__":
    unittest.main()
