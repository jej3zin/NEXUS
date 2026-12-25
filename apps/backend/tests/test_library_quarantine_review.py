import hashlib
import os
from pathlib import Path
import sqlite3
from contextlib import contextmanager
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_quarantine_guardian import REVIEW, RELEASE
from nexus.library_quarantine_store import initialize, register, apply_event
from nexus.library_quarantine_state import Event
from nexus.library_quarantine_stage import initialize_objects
from nexus.library_scanner_evidence_store import initialize_evidence, record_evidence
from nexus.library_scanner_contract import Evidence, Verdict
from nexus import library_quarantine_review as review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.private = self.root/"objects"
        self.private.mkdir(mode=0o700)
        self.fd = os.open(self.private, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        initialize_objects(self.db)
        initialize_evidence(self.db)
        review.initialize_reviews(self.db)
        self.guardian = RuntimeGuardian(self.root/"guardian.sqlite", Policy(
            allowed=frozenset({REVIEW, RELEASE, "guardian.stop", "guardian.resume"})))
        self.kw = dict(policy_id="qualified-test", max_bytes=1024, cancelled=lambda: False)

    def stage(self, verdict=None, *, policy_id="qualified-test"):
        from uuid import uuid4
        name = uuid4().hex
        data = b"NEXUS harmless review fixture"
        path = self.private/name
        path.write_bytes(data)
        path.chmod(0o600)
        digest = hashlib.sha256(data).hexdigest()
        self.db.execute("BEGIN IMMEDIATE")
        item = register(self.db, digest, len(data), "fixture")
        self.db.execute("INSERT INTO quarantine_objects VALUES(?,?)", (item,name))
        apply_event(self.db, item, 0, Event.START_SCAN)
        if verdict is None:
            apply_event(self.db, item, 1, Event.SCAN_ERROR)
        else:
            evidence = Evidence(verdict, digest, len(data), "clamav", "1.5.5",
                "cvd:main63:daily28221:bytecode339:sha256:"+"a"*64, policy_id)
            record_evidence(self.db, item, 1, evidence, policy_id=policy_id)
        self.db.commit()
        return item, path

    def make_review(self, item, intent=review.ReviewIntent.REQUEST_RELEASE, **kwargs):
        return review.guarded_review(self.guardian, self.db, self.fd, item, 2,
            intent=intent, **(self.kw | kwargs))

    def evaluate(self, item, receipt, **kwargs):
        return review.guarded_evaluate_release(self.guardian, self.db, self.fd, item, 2,
            review_id=receipt.review_id, **(self.kw | kwargs))

    def count(self, table):
        return self.db.execute("SELECT count(*) FROM "+table).fetchone()[0]

    def test_all_state_classes_stay_quarantined(self):
        for verdict, blocker in (
            (Verdict.DETECTED, review.Blocker.DETECTED),
            (Verdict.SUSPICIOUS, review.Blocker.SUSPICIOUS),
            (Verdict.ERROR, review.Blocker.INCONCLUSIVE),
            (None, review.Blocker.NO_CURRENT_EVIDENCE),
            (Verdict.CLEAN, review.Blocker.COVERAGE_UNQUALIFIED),
        ):
            with self.subTest(verdict=verdict):
                item, path = self.stage(verdict)
                before = self.db.execute("SELECT state,revision FROM quarantine_items WHERE id=?",
                                         (item,)).fetchone()
                receipt = self.make_review(item)
                evaluation = self.evaluate(item, receipt)
                self.assertEqual(receipt.blocker, blocker)
                self.assertEqual(evaluation.blocker, blocker)
                self.assertFalse(evaluation.allowed)
                self.assertEqual(self.db.execute("SELECT state,revision FROM quarantine_items WHERE id=?",
                                                (item,)).fetchone(), before)
                self.assertTrue(path.exists())
        self.assertEqual(self.count("quarantine_reviews"), 5)
        self.assertEqual(self.count("quarantine_release_evaluations"), 5)
        self.assertEqual(self.db.execute("SELECT DISTINCT outcome FROM quarantine_release_evaluations").fetchall(),
                         [("blocked",)])
        self.assertTrue(self.guardian.audit(action=REVIEW))
        self.assertTrue(self.guardian.audit(action=RELEASE))

    def test_keep_intent_and_current_policy(self):
        item, _ = self.stage(Verdict.CLEAN, policy_id="old")
        receipt = self.make_review(item)
        self.assertEqual(receipt.blocker, review.Blocker.POLICY_MISMATCH)
        self.assertEqual(self.evaluate(item, receipt).blocker, review.Blocker.POLICY_MISMATCH)
        receipt = self.make_review(item, review.ReviewIntent.KEEP_QUARANTINED)
        self.assertEqual(self.evaluate(item, receipt).blocker, review.Blocker.REVIEW_KEEP)

    def test_permissions_are_independent(self):
        item, _ = self.stage(Verdict.CLEAN)
        denied = RuntimeGuardian(self.root/"denied.sqlite", Policy())
        with self.assertRaises(PermissionError):
            review.guarded_review(denied, self.db, self.fd, item, 2,
                intent=review.ReviewIntent.REQUEST_RELEASE, **self.kw)
        self.assertEqual(self.count("quarantine_reviews"), 0)
        receipt = self.make_review(item)
        review_only = RuntimeGuardian(self.root/"review-only.sqlite",
            Policy(allowed=frozenset({REVIEW})))
        with self.assertRaises(PermissionError):
            review.guarded_evaluate_release(review_only, self.db, self.fd, item, 2,
                review_id=receipt.review_id, **self.kw)
        self.assertEqual(self.count("quarantine_release_evaluations"), 0)

    def test_stale_revision_and_wrong_item(self):
        item, _ = self.stage(Verdict.CLEAN)
        other, _ = self.stage(Verdict.CLEAN)
        receipt = self.make_review(item)
        with self.assertRaises(PermissionError):
            self.evaluate(other, receipt)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            apply_event(self.db, item, 2, Event.START_SCAN)
        with self.assertRaises(RuntimeError):
            self.evaluate(item, receipt)
        self.assertEqual(self.count("quarantine_release_evaluations"), 0)

    def test_changed_evidence_and_policy_invalidates_receipt(self):
        item, _ = self.stage(Verdict.CLEAN)
        receipt = self.make_review(item)
        with self.assertRaises(PermissionError):
            self.evaluate(item, receipt, policy_id="new-policy")
        with self.db:
            self.db.execute("UPDATE quarantine_evidence SET engine_version='1.5.6' WHERE item_id=?", (item,))
        with self.assertRaises(PermissionError):
            self.evaluate(item, receipt)
        self.assertEqual(self.count("quarantine_release_evaluations"), 0)

    def test_integrity_tampering_and_inconsistent_evidence(self):
        item, path = self.stage(Verdict.CLEAN)
        receipt = self.make_review(item)
        path.write_bytes(b"X"*path.stat().st_size)
        with self.assertRaises(RuntimeError):
            self.evaluate(item, receipt)
        self.assertEqual(self.count("quarantine_release_evaluations"), 0)
        other, _ = self.stage(Verdict.SUSPICIOUS)
        with self.db:
            self.db.execute("UPDATE quarantine_evidence SET verdict='clean' WHERE item_id=?", (other,))
        with self.assertRaises(RuntimeError):
            self.make_review(other)

    def test_revocation_and_cancellation_no_receipt(self):
        item, _ = self.stage(Verdict.SUSPICIOUS)
        with self.assertRaises(InterruptedError):
            self.make_review(item, cancelled=lambda: True)
        original = review.verified_input

        @contextmanager
        def revoke(*args, **kwargs):
            with original(*args, **kwargs) as fd:
                self.guardian.set_stopped(True)
                yield fd

        with patch.object(review, "verified_input", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.make_review(item)
        self.assertEqual(self.count("quarantine_reviews"), 0)

    def test_file_replaced_during_review(self):
        item, path = self.stage(Verdict.SUSPICIOUS)
        original = review.verified_input

        @contextmanager
        def replace(*args, **kwargs):
            with original(*args, **kwargs) as fd:
                data = path.read_bytes()
                substitute = self.private/"replacement"
                substitute.write_bytes(data)
                substitute.chmod(0o600)
                substitute.rename(path)
                yield fd

        with patch.object(review, "verified_input", side_effect=replace):
            with self.assertRaises(RuntimeError):
                self.make_review(item)
        self.assertEqual(self.count("quarantine_reviews"), 0)


if __name__ == "__main__":
    unittest.main()
