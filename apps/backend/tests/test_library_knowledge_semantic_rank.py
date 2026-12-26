import math
import unittest
from dataclasses import replace
from hashlib import sha256
from struct import pack
from unittest.mock import patch

from nexus import library_knowledge_classification as c
from nexus import library_knowledge_progress as ledger
from nexus import library_knowledge_reader as reader
from nexus import library_knowledge_search_batch as batch
from nexus import library_knowledge_semantic_plan as s
from nexus import library_knowledge_semantic_rank as r
from nexus.library_inventory import InventoryEntry
from nexus.library_knowledge_preview import SourceClaim, preview


class SemanticRankTests(unittest.TestCase):
    def setUp(self):
        self.profile = s.EmbeddingProfile("ollama", "nomic-embed-text:latest", "b"*64, 2048, 3)
        self.sources = self.source(b"a"), self.source(b"b")
        self.options = dict(purpose=c.ReferencePurpose.FACT_CLAIMS, query="synthetic", limit=3,
                            profile=self.profile)
        self.plan = s.plan(self.sources, **self.options)
        self.options["expected_plan_sha256"] = self.plan.identity
        self.requests = r.requests(self.sources, **self.options)
        self.evidence = tuple(r.capture(req, vector) for req, vector in zip(self.requests,
                            ((1,0,0), (5,0,0), (1,1,0), (-1,0,0), (0,1,0))))

    @staticmethod
    def source(name):
        root = b"Library/Documents"
        scope = reader.Scope("fixture-volume", "/synthetic", root)
        data = b'{"text":"synthetic a"}\n{"text":"fiction"}\n{"text":"synthetic b"}\n'
        entry = InventoryEntry(root+b"/"+name+b".jsonl", len(data), 1, 2, 3)
        claim = SourceClaim(scope.uuid, root, entry, "jsonl", sha256(data).hexdigest(), "a"*64)
        candidate = preview(claim, data, cancelled=lambda: False)
        decisions = tuple(c.ClassDecision(i, digest, c.EvidenceClass.FICTION if i==2
                          else c.EvidenceClass.FACT_CLAIM)
                          for i,digest in enumerate(candidate.record_sha256,1))
        job = ledger.plan(scope, claim, candidate, decisions)
        return batch.Source(scope, claim, candidate, decisions, job.identity)

    def rank(self, evidence=None, sources=None, cancelled=lambda: False, **changes):
        return r.rank(self.sources if sources is None else sources,
                      **(self.options | changes), evidence=self.evidence if evidence is None else evidence,
                      cancelled=cancelled)

    def test_exact_requests_and_digest_only_hits(self):
        self.assertIsNone(self.requests[0].occurrence)
        self.assertEqual(self.requests[0].input_sha256, sha256(b"synthetic").hexdigest())
        self.assertEqual(tuple(x.occurrence for x in self.requests[1:]), self.plan.occurrences)
        self.assertEqual(len({x.identity for x in self.requests}), 5)
        for x in self.requests[1:]:
            self.assertEqual(x.input_sha256, x.occurrence.record_sha256)
        result = self.rank()
        self.assertEqual(result.eligible_occurrences, 4)
        self.assertEqual([x.occurrence for x in result.hits],
                         [self.requests[i].occurrence for i in (1,2,4)])
        self.assertEqual(result.hits[0].score, 1)
        self.assertAlmostEqual(result.hits[1].score, math.sqrt(.5))
        self.assertEqual(result.hits[2].score, 0)
        self.assertTrue(result.review_required)
        self.assertFalse(result.inference_verified)
        self.assertFalse(result.factual_verification)
        self.assertFalse(result.production_qualified)
        self.assertNotIn("synthetic", repr(result))
        self.assertNotIn("values=", repr(self.evidence))
        self.assertEqual(self.evidence[0].vector_sha256, sha256(pack(">3d", 1,0,0)).hexdigest())
        self.assertEqual(result, self.rank(tuple(reversed(self.evidence)), tuple(reversed(self.sources))))

    def test_ties_and_negative_similarity(self):
        opts = self.options | {"limit": 4}
        plan = s.plan(self.sources, **{k:v for k,v in opts.items() if k!="expected_plan_sha256"})
        opts["expected_plan_sha256"] = plan.identity
        reqs = r.requests(self.sources, **opts)
        ev = tuple(r.capture(req,(1,0,0) if i==0 else (-1,0,0)) for i,req in enumerate(reqs))
        result = r.rank(self.sources, **opts, evidence=ev, cancelled=lambda: False)
        self.assertEqual(tuple(h.occurrence for h in result.hits), plan.occurrences)
        self.assertEqual([h.score for h in result.hits], [-1]*4)

    def test_reject_missing_duplicate_extra_and_changed_evidence(self):
        for ev in (self.evidence[:-1], self.evidence+(self.evidence[0],),
                   (self.evidence[1],)+self.evidence[1:], list(self.evidence),
                   (replace(self.evidence[0], values=(0.,1.,0.)),)+self.evidence[1:],
                   (replace(self.evidence[0], vector_sha256="e"*64),)+self.evidence[1:]):
            with self.subTest(case=type(ev),length=len(ev)):
                with self.assertRaises(ValueError):
                    self.rank(ev)

    def test_reject_stale_plan_and_substituted_request(self):
        q = self.requests[0]
        for changed in (replace(q,input_sha256="a"*64), replace(q,plan_sha256="a"*64),
                        replace(q,profile=replace(self.profile,digest="a"*64)),
                        replace(q,occurrence=self.requests[1].occurrence)):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    self.rank((replace(self.evidence[0],request=changed),)+self.evidence[1:])
        for change in (dict(query="Synthetic"), dict(limit=1),
                       dict(profile=replace(self.profile,dimensions=2)),
                       dict(purpose=c.ReferencePurpose.FICTION)):
            with self.subTest(change=change):
                with self.assertRaises(ValueError): self.rank(**change)
        with self.assertRaises(PermissionError): self.rank(purpose=c.ReferencePurpose.VERIFIED_FACTS)
        with self.assertRaises(ValueError):
            r.capture(replace(q,identity="c"*64),(1,0,0))

    def test_invalid_vectors_and_stable_extreme_normalization(self):
        q = self.requests[0]
        for vector in ((), (1,2), (1,2,3,4), (0,0,0), (True,0,0), (math.nan,0,0),
                       (math.inf,0,0), (-math.inf,0,0), (1e101,0,0), (10**400,0,0),
                       ("1",0,0), [1,0,0]):
            with self.subTest(vector=vector):
                with self.assertRaises(ValueError): r.capture(q,vector)
                with self.assertRaises(ValueError):
                    self.rank((replace(self.evidence[0],values=vector),)+self.evidence[1:])
        for tiny in (5e-324, 1e100):
            ev = (r.capture(q,(tiny,tiny,0)), r.capture(self.requests[1],(tiny,tiny,0)))+self.evidence[2:]
            self.assertAlmostEqual(self.rank(ev).hits[0].score,1)

    def test_cancel_and_timeout_before_result(self):
        for stop_after in (1,4,10,11):
            calls=0
            def cancelled():
                nonlocal calls
                calls+=1
                return calls>=stop_after
            with self.subTest(stop_after=stop_after):
                with self.assertRaises(InterruptedError): self.rank(cancelled=cancelled)
        with patch.object(r,"monotonic",side_effect=[0,0,6]):
            with self.assertRaises(TimeoutError): self.rank()

    def test_claims_do_not_prove_inference_and_digest_changes(self):
        # Deliberately resealed synthetic vector: integrity is not authentication.
        altered=(r.capture(self.requests[0],(0,1,0)),)+self.evidence[1:]
        first, second=self.rank(),self.rank(altered)
        self.assertNotEqual(first.evidence_sha256,second.evidence_sha256)
        self.assertNotEqual(first.hits,second.hits)
        self.assertFalse(second.inference_verified)
