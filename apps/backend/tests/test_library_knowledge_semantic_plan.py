import unittest
from dataclasses import replace
from hashlib import sha256

from nexus.library_inventory import InventoryEntry
from nexus.library_knowledge_preview import SourceClaim, preview
from nexus import library_knowledge_classification as c
from nexus import library_knowledge_reader as reader
from nexus import library_knowledge_progress as ledger
from nexus import library_knowledge_search_batch as batch
from nexus import library_knowledge_semantic_plan as s


class SemanticPlanTests(unittest.TestCase):
    def source(self, name=b"a", count=4, mixed=True):
        data = b"".join(b'{"text":"synthetic %d"}\n' % i for i in range(count))
        root = b"Library/Documents"
        scope = reader.Scope("fixture-volume", "/synthetic", root)
        entry = InventoryEntry(root+b"/"+name+b".jsonl", len(data), 1, 2, 3)
        claim = SourceClaim(scope.uuid, root, entry, "jsonl", sha256(data).hexdigest(), "a"*64)
        candidate = preview(claim, data, cancelled=lambda: False)
        decisions = tuple(c.ClassDecision(i, digest, c.EvidenceClass.FICTION
            if mixed and i % 2 == 0 else c.EvidenceClass.FACT_CLAIM)
            for i, digest in enumerate(candidate.record_sha256, 1))
        job = ledger.plan(scope, claim, candidate, decisions)
        return batch.Source(scope, claim, candidate, decisions, job.identity)

    def setUp(self):
        self.profile = s.EmbeddingProfile("ollama", "nomic-embed-text:latest", "b"*64, 2048, 768)
        self.a, self.b = self.source(), self.source(b"b")

    def plan(self, sources=None, **kwargs):
        options = dict(purpose=c.ReferencePurpose.FACT_CLAIMS, query="synthetic", limit=3, profile=self.profile)
        options.update(kwargs)
        return s.plan((self.a, self.b) if sources is None else sources, **options)

    def test_exact_order_independent_and_class_separated(self):
        result = self.plan()
        self.assertEqual(result, self.plan((self.b, self.a)))
        self.assertEqual(len(result.occurrences), 4)
        self.assertEqual({x.ordinal for x in result.occurrences}, {1, 3})
        self.assertEqual({x.evidence_class for x in result.occurrences}, {c.EvidenceClass.FACT_CLAIM})
        self.assertEqual(len({x.job_sha256 for x in result.occurrences}), 2)
        self.assertTrue(result.review_required)
        self.assertFalse(result.factual_verification)
        self.assertFalse(result.production_qualified)
        self.assertNotIn("synthetic", repr(result))
        for source in (self.a, self.b):
            job = ledger.plan(source.scope, source.claim, source.candidate, source.decisions)
            previous = job.identity
            checkpoints = {}
            for item in job.plan.decisions:
                previous = ledger._checkpoint_digest(job, previous, item)
                checkpoints[item.ordinal] = previous
            for item in result.occurrences:
                if item.job_sha256 == job.identity:
                    self.assertEqual(item.checkpoint_sha256, checkpoints[item.ordinal])
                    self.assertEqual(item.record_sha256, source.candidate.record_sha256[item.ordinal-1])

    def test_exact_query_model_purpose_and_limit_change_identity(self):
        original = self.plan().identity
        for options in (dict(query="Synthetic"), dict(limit=2), dict(purpose=c.ReferencePurpose.FICTION),
            dict(profile=replace(self.profile, digest="c"*64)),
            dict(profile=replace(self.profile, model="qwen3-embedding:0.6b")),
            dict(profile=replace(self.profile, provider="llamacpp")),
            dict(profile=replace(self.profile, dimensions=512)),
            dict(profile=replace(self.profile, context_tokens=4096))):
            with self.subTest(options=options):
                self.assertNotEqual(original, self.plan(**options).identity)

    def test_budget_no_truncation(self):
        self.assertEqual(len(self.plan((self.source(count=16, mixed=False),)).occurrences), 16)
        for sources in ((self.source(count=17, mixed=False),), (self.a, self.a), (), (self.a,)*5):
            with self.subTest(sources=len(sources)):
                with self.assertRaises(ValueError):
                    self.plan(sources)
        with self.assertRaises(ValueError):
            self.plan(purpose=c.ReferencePurpose.UNKNOWN)
        with self.assertRaises(PermissionError):
            self.plan(purpose=c.ReferencePurpose.VERIFIED_FACTS)

    def test_reject_stale_job_and_invalid_profile(self):
        with self.assertRaises(ValueError):
            self.plan((replace(self.a, expected_job_sha256="f"*64),))
        for options in (dict(digest="sha256:"+"a"*64), dict(digest="bad"), dict(dimensions=True),
                        dict(dimensions=2049), dict(provider="remote"), dict(model="x:cloud"),
                        dict(context_tokens=0)):
            with self.subTest(options=options):
                with self.assertRaises(ValueError):
                    replace(self.profile, **options)
        with self.assertRaises(ValueError):
            self.plan(profile={})
        with self.assertRaises(ValueError):
            self.plan(query="\x00")
