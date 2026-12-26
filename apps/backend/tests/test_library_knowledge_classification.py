from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_inventory import InventoryEntry
from nexus.library_knowledge_preview import SourceClaim, preview
from nexus import library_knowledge_classification as c

DATA = (b'{"text":"A fixture claim","verified":true}\n'
        b'{"text":"A provisional explanation"}\n'
        b'{"text":"I prefer this"}\n'
        b'{"text":"An invented world","kind":"fact"}\n'
        b'{"text":"Unknown origin"}\n'
        b'{"text":"An invented world","kind":"fact"}\n')
NO = lambda: False
K = c.EvidenceClass
P = c.ReferencePurpose


def fixture():
    root = b"Library/Documents"
    e = InventoryEntry(root+b"/fixture.jsonl", len(DATA), 11, 12, 13)
    claim = SourceClaim("fixture-volume", root, e, "jsonl", sha256(DATA).hexdigest(), "a"*64)
    candidate = preview(claim, DATA, cancelled=NO)
    classes = (K.FACT_CLAIM, K.HYPOTHESIS, K.OPINION, K.FICTION, K.UNKNOWN, K.FICTION)
    decisions = tuple(c.ClassDecision(i, digest, kind)
                      for i, (digest, kind) in enumerate(zip(candidate.record_sha256, classes), 1))
    return candidate, decisions


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.candidate, self.decisions = fixture()
        self.plan = c.plan(self.candidate, self.decisions)
        self.guardian = self.guard("guardian")

    def guard(self, name, allowed=frozenset({c.CLASSIFY, "guardian.stop", "guardian.resume"}),
              approvals=frozenset({c.REVIEW})):
        return RuntimeGuardian(self.folder/(name+".sqlite"), Policy(allowed, approvals))

    def token(self, guardian=None, decisions=None):
        return (guardian or self.guardian).approve(c.REVIEW,
            c.approval_scope(self.candidate, self.decisions if decisions is None else decisions))

    def review(self, *, guardian=None, approval=None, decisions=None, expected=None, cancelled=NO):
        g = guardian or self.guardian
        d = self.decisions if decisions is None else decisions
        return c.guarded_review(g, self.candidate, d,
            expected_plan_sha256=self.plan.identity if expected is None else expected,
            approval=self.token(g, d) if approval is None else approval, cancelled=cancelled)

    def test_all_classes_and_exact_duplicate_occurrences(self):
        self.assertEqual(self.plan, c.plan(self.candidate, self.decisions))
        self.assertEqual(self.plan.preview_identity, self.candidate.identity)
        self.assertEqual(self.plan.batch_sha256, self.candidate.batch_sha256)
        self.assertEqual(self.decisions[3].record_sha256, self.decisions[5].record_sha256)
        self.assertEqual([d.ordinal for d in self.plan.decisions], list(range(1,7)))
        self.assertTrue(self.plan.review_required)
        self.assertFalse(self.plan.factual_verification)
        self.assertFalse(self.plan.production_qualified)

    def test_each_class_is_explicitly_routed_and_verified_facts_empty(self):
        for purpose, ordinals in (
            (P.FACT_CLAIMS, [1]), (P.HYPOTHESES, [2]), (P.OPINIONS, [3]),
            (P.FICTION, [4,6]), (P.UNKNOWN, [5]), (P.VERIFIED_FACTS, []),
        ):
            with self.subTest(purpose=purpose):
                items = c.reference_candidates(self.candidate, self.decisions,
                        purpose=purpose, expected_plan_sha256=self.plan.identity)
                self.assertEqual([x.ordinal for x in items], ordinals)
        # Source-supplied "verified" and "kind":"fact" cannot promote anything.
        self.assertFalse(self.plan.factual_verification)
        with self.assertRaises(ValueError):
            c.reference_candidates(self.candidate, self.decisions, purpose="verified_facts",
                                   expected_plan_sha256=self.plan.identity)

    def test_exact_coverage_and_wrong_records_denied(self):
        for decisions in (self.decisions[:-1], self.decisions[::-1], list(self.decisions),
                          (self.decisions[0],)*6,
                          (replace(self.decisions[0], record_sha256="b"*64),)+self.decisions[1:],
                          (replace(self.decisions[0], ordinal=2),)+self.decisions[1:]):
            with self.subTest(decisions=decisions), self.assertRaises(ValueError):
                c.plan(self.candidate, decisions)
        for changes in ({"evidence_class": "verified_fact"}, {"evidence_class": "fact_claim"},
                        {"ordinal": True}, {"ordinal": 0}, {"ordinal": 101},
                        {"record_sha256": "unknown"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.decisions[0], **changes)

    def test_plan_binds_preview_and_classification(self):
        changed = (replace(self.decisions[0], evidence_class=K.UNKNOWN),)+self.decisions[1:]
        changed_plan = c.plan(self.candidate, changed)
        self.assertNotEqual(changed_plan.identity, self.plan.identity)
        for binding in ("identity", "source_sha256", "batch_sha256"):
            with self.subTest(binding=binding):
                different = replace(self.candidate, **{binding:"b"*64})
                self.assertNotEqual(c.plan(different,self.decisions).identity,self.plan.identity)
        # Distinct duplicate occurrences can carry distinct labels; no collapse.
        other = self.decisions[:-1]+(replace(self.decisions[-1], evidence_class=K.UNKNOWN),)
        self.assertNotEqual(c.plan(self.candidate,other).identity,self.plan.identity)
        with self.assertRaises(ValueError):
            c.reference_candidates(self.candidate, changed, purpose=P.FACT_CLAIMS,
                                   expected_plan_sha256=self.plan.identity)

    def test_invalid_preview_bounds(self):
        for records in ((), ("a"*64,)*101, list(self.candidate.record_sha256),
                        ("not-a-hash",)+self.candidate.record_sha256[1:]):
            with self.subTest(records=type(records)), self.assertRaises(ValueError):
                c.plan(replace(self.candidate, record_sha256=records), self.decisions)
        with self.assertRaises(ValueError):
            c.plan(object(), self.decisions)

    def test_review_exact_one_use_and_no_truth_authority(self):
        token = self.token()
        result = self.review(approval=token)
        self.assertEqual(result.plan, self.plan)
        self.assertTrue(result.classification_reviewed)
        self.assertTrue(result.content_review_required)
        self.assertFalse(result.factual_verification)
        self.assertFalse(result.production_qualified)
        self.assertTrue(self.guardian.audit(action=c.REVIEW, decision="allow"))
        with self.assertRaises(PermissionError):
            self.review(approval=token)
        self.assertEqual(c.reference_candidates(self.candidate,result.plan.decisions,
            purpose=P.VERIFIED_FACTS,expected_plan_sha256=result.plan.identity),())

    def test_missing_permissions_and_wrong_intent_denied(self):
        with self.assertRaises(PermissionError):
            self.review(approval="")
        with self.assertRaises(ValueError):
            self.review(expected="b"*64)
        changed = (replace(self.decisions[0], evidence_class=K.UNKNOWN),)+self.decisions[1:]
        with self.assertRaises(PermissionError):
            self.review(decisions=changed, expected=c.plan(self.candidate,changed).identity,
                        approval=self.token())
        g = self.guard("no-prepare", allowed=frozenset())
        with self.assertRaises(PermissionError):
            self.review(guardian=g)
        g = self.guard("always", allowed=frozenset({c.CLASSIFY,c.REVIEW}), approvals=frozenset())
        with self.assertRaises(PermissionError):
            self.review(guardian=g, approval="not-a-grant")
        self.assertFalse(self.guardian.status()["stopped"])

    def test_cancellation_and_revocation(self):
        with self.assertRaises(InterruptedError):
            self.review(cancelled=lambda: True)
        checks = iter((False,True))
        with self.assertRaises(InterruptedError):
            self.review(cancelled=lambda: next(checks))
        token = self.token()
        self.guardian.set_stopped(True)
        self.guardian.set_stopped(False)
        with self.assertRaises(PermissionError):
            self.review(approval=token)


if __name__ == "__main__":
    unittest.main()
