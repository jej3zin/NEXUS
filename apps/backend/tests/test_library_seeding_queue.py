"""Real SQLite and Guardian planning tests; no file sharing or network."""
from contextlib import closing
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import time
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_seeding_guardian as gates
from nexus import library_seeding_queue as queue
from nexus.library_seeding_state import Event, State
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

ID = "a" * 32
STOP = lambda: False
ALLOWED = frozenset({gates.PLAN, gates.READ, gates.CONTROL, gates.RECOVER,
                     "guardian.stop", "guardian.resume"})
REQUIRED = frozenset({gates.REDISTRIBUTION, "network.external"})


def digest(label):
    return hashlib.sha256(label.encode()).hexdigest()


class SeedingQueueTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / "queue"
        self.directory.mkdir(mode=0o700)
        self.path = self.directory / "seeding.sqlite"
        self.db = sqlite3.connect(self.path, timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.guardian = self.guard()
        self.now = int(time())
        self.intent = queue.Intent(ID, *(digest(s) for s in (
            "content", "metadata", "rights", "policy", "audience")),
            65536, 131072, 65536, 30, 1, self.now + 300)

    def guard(self, allowed=ALLOWED, required=REQUIRED, filename="guardian.sqlite"):
        return RuntimeGuardian(self.root / filename, Policy(allowed, required))

    def token(self, intent=None, guardian=None):
        return (guardian or self.guardian).approve(gates.REDISTRIBUTION,
                                                   (intent or self.intent).scope())

    def enqueue(self, intent=None, *, guardian=None, approval=None, cancelled=STOP):
        intent = intent or self.intent
        guardian = guardian or self.guardian
        if approval is None:
            approval = self.token(intent, guardian)
        return gates.guarded_enqueue(guardian, self.db, intent, approval=approval, cancelled=cancelled)

    def page(self, **kwargs):
        return gates.guarded_page(self.guardian, self.db, cancelled=STOP, **kwargs)

    def control(self, revision, event):
        return gates.guarded_control(self.guardian, self.db, ID, revision, event, cancelled=STOP)

    def recover(self, revision, fd=None):
        return gates.guarded_recover(self.guardian, self.db, self.fd if fd is None else fd,
                                     ID, revision, cancelled=STOP)

    def test_durable_proposal_and_no_persisted_approval_or_auto_restart(self):
        token = self.token()
        first = self.enqueue(approval=token)
        self.assertEqual((first.state, first.revision, first.intent), (State.PROPOSED, 0, self.intent))
        self.assertTrue(self.guardian.audit(action=gates.REDISTRIBUTION, decision="allow"))
        with self.assertRaises(PermissionError):
            self.enqueue(approval=token)
        self.control(0, Event.PAUSE)
        self.db.close()
        self.db = sqlite3.connect(self.path, timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        # Fresh Guardian instance (in-memory approvals do not survive restart).
        self.guardian = self.guard()
        with self.assertRaises(PermissionError):
            self.enqueue(approval=token)
        current = self.enqueue()
        self.assertEqual((current.sequence, current.state, current.revision),
                         (first.sequence, State.PAUSED, 1))
        self.assertNotIn(token, "\n".join(self.db.iterdump()))
        self.assertNotIn("approval", str(queue._SCHEMA).lower())
        self.assertEqual(self.db.execute("SELECT count(*) FROM seeding_history").fetchone()[0], 1)

    def test_approval_scope_binds_every_intent_field(self):
        replacements = dict(request_id="b"*32, content_sha256=digest("new-content"),
            metainfo_sha256=digest("new-metadata"), rights_digest=digest("new-rights"),
            policy_digest=digest("new-policy"), audience_digest=digest("new-audience"),
            content_bytes=32768, max_upload_bytes=65536, max_rate_bytes_per_sec=32768,
            max_runtime_seconds=15, expires_at=self.now+301)
        for name, value in replacements.items():
            with self.subTest(field=name):
                changed = replace(self.intent, **{name:value})
                self.assertNotEqual(changed.scope(), self.intent.scope())
                with self.assertRaises(PermissionError):
                    self.enqueue(changed, approval=self.token())
        # Peer count is fixed at one in this qualification profile.
        with self.assertRaises(ValueError):
            replace(self.intent, max_peers=2)
        self.assertEqual(self.page(), ())

    def test_independent_permissions_and_explicit_token_required(self):
        with self.assertRaises(PermissionError):
            self.enqueue(approval="")
        no_plan = self.guard(ALLOWED-{gates.PLAN}, REQUIRED, "no-plan.sqlite")
        with self.assertRaises(PermissionError):
            self.enqueue(guardian=no_plan)
        no_rights = self.guard(ALLOWED, frozenset(), "no-rights.sqlite")
        with self.assertRaises(PermissionError):
            self.enqueue(guardian=no_rights, approval="invented")
        unconditional = self.guard(ALLOWED|{gates.REDISTRIBUTION}, frozenset(), "allow.sqlite")
        with self.assertRaises(PermissionError):
            self.enqueue(guardian=unconditional, approval="invented")
        network = self.guardian.approve("network.external", self.intent.scope())
        with self.assertRaises(PermissionError):
            self.enqueue(approval=network)
        acquisition = self.guard(frozenset({"library.acquisition.enqueue"}),
                                 REQUIRED, "acquisition.sqlite")
        with self.assertRaises(PermissionError):
            self.enqueue(guardian=acquisition)
        self.assertEqual(self.page(), ())

    def test_expired_approval_and_plan_lifetime(self):
        with patch("nexus.guardian.monotonic", return_value=100):
            token = self.token()
        with patch("nexus.guardian.monotonic", return_value=161):
            with self.assertRaises(PermissionError):
                self.enqueue(approval=token)
        for expiry in (self.now-1, self.now+queue.MAX_PLAN_AGE+10):
            with self.subTest(expiry=expiry):
                with self.assertRaises(PermissionError):
                    self.enqueue(replace(self.intent, expires_at=expiry))
        self.assertEqual(self.page(), ())

    def test_expiry_during_publication_rolls_back(self):
        token = self.token()
        with patch.object(gates, "time", side_effect=(self.now,)*3+(self.intent.expires_at,)):
            with self.assertRaises(PermissionError):
                self.enqueue(approval=token)
        self.assertEqual(self.page(), ())
        self.assertFalse(self.db.in_transaction)

    def test_revocation_and_cancellation_no_publication(self):
        original = gates._transaction

        def revoke(*args, **kwargs):
            self.guardian.set_stopped(True)
            return original(*args, **kwargs)

        with patch.object(gates, "_transaction", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.enqueue()
        self.guardian.set_stopped(False)
        with self.assertRaises(InterruptedError):
            self.enqueue(cancelled=lambda: True)
        checks = iter((False,False,False,True))
        with self.assertRaises(InterruptedError):
            self.enqueue(cancelled=lambda: next(checks))
        self.assertEqual(self.page(), ())
        self.assertFalse(self.db.in_transaction)

    def test_capacity_fifo_pagination_and_idempotency_conflict(self):
        with patch.object(queue, "MAX_JOBS", 2):
            first = self.enqueue()
            second = self.enqueue(replace(self.intent, request_id="b"*32))
            self.assertEqual(self.page(limit=1), (first,))
            self.assertEqual(self.page(after=first.sequence), (second,))
            self.assertEqual(self.enqueue(), first)  # new approval, immutable fields
            with self.assertRaises(RuntimeError):
                self.enqueue(replace(self.intent, rights_digest=digest("different")))
            with self.assertRaises(RuntimeError):
                self.enqueue(replace(self.intent, request_id="c"*32))
        for options in ({"limit":0}, {"limit":True}, {"after":-1}, {"state":"proposed"},
                        {"limit":queue.MAX_PAGE+1}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.page(**options)

    def test_strict_metadata_and_limit_validation(self):
        for name, value in (
            ("request_id", "path/to/file"), ("content_sha256", "not-a-digest"),
            ("rights_digest", "private-license"), ("audience_digest", "https://private"),
            ("content_bytes", 0), ("content_bytes", queue.MAX_CONTENT_BYTES+1),
            ("max_upload_bytes", queue.MAX_UPLOAD_BYTES+1), ("max_upload_bytes", True),
            ("max_rate_bytes_per_sec", queue.MAX_RATE+1), ("max_runtime_seconds", 121),
            ("max_peers", 0), ("expires_at", 2**63),
        ):
            with self.subTest(name=name,value=value), self.assertRaises(ValueError):
                replace(self.intent, **{name:value})
        self.assertEqual(self.page(), ())

    def test_control_guards_and_generic_transition_denial(self):
        self.enqueue()
        for event in (Event.VERIFY, Event.VERIFIED, Event.START_AUTHORIZED, Event.FINISH, "pause"):
            with self.assertRaises(PermissionError):
                self.control(0, event)
        self.db.execute("BEGIN IMMEDIATE")
        for event in (Event.VERIFIED, Event.START_AUTHORIZED, Event.FINISH):
            with self.assertRaises(PermissionError):
                queue.apply_event(self.db, ID, 0, event)
        self.db.commit()
        self.assertEqual(self.page()[0].state, State.PROPOSED)
        read_only = self.guard(frozenset({gates.READ}), frozenset(), "read.sqlite")
        self.assertEqual(len(gates.guarded_page(read_only, self.db, cancelled=STOP)), 1)
        with self.assertRaises(PermissionError):
            gates.guarded_control(read_only, self.db, ID, 0, Event.CANCEL, cancelled=STOP)
        with closing(sqlite3.connect(self.path, timeout=.15)) as other:
            gates.guarded_control(self.guardian, other, ID, 0, Event.PAUSE, cancelled=STOP)
        with self.assertRaises(RuntimeError):
            self.control(0, Event.CANCEL)
        self.assertEqual(self.control(1, Event.CANCEL).state, State.CANCELLED)

    def test_passive_recovery_checks_cooperative_lease_and_exact_db_directory(self):
        self.enqueue()
        # Internal synthetic metadata only; no verified or seeding state
        # can be published by R2's transition function.
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db, ID, 0, Event.VERIFY)
        self.db.commit()
        with self.assertRaises(PermissionError):
            self.control(1, Event.CANCEL)
        with worker_lease(self.fd):
            with self.assertRaises(WorkerBusy):
                self.recover(1)
        other = self.root / "other"
        other.mkdir(mode=0o700)
        fd = os.open(other, os.O_RDONLY|os.O_DIRECTORY)
        try:
            with self.assertRaises(PermissionError):
                self.recover(1, fd)
        finally:
            os.close(fd)
        self.assertEqual(self.page()[0].state, State.VERIFYING)
        self.assertEqual(self.recover(1).state, State.INTERRUPTED)
        with self.assertRaises(PermissionError):
            self.control(2, Event.START_AUTHORIZED)

    def test_persistent_durable_database_required_for_guarded_operations(self):
        with closing(sqlite3.connect(":memory:", timeout=.15)) as memory:
            queue.initialize(memory)
            with self.assertRaises((RuntimeError, PermissionError)):
                gates.guarded_enqueue(self.guardian, memory, self.intent,
                                      approval=self.token(), cancelled=STOP)
        self.db.execute("PRAGMA synchronous=OFF")
        with self.assertRaises(RuntimeError):
            self.enqueue()
        self.db.execute("PRAGMA synchronous=FULL")
        self.assertEqual(self.page(), ())
        self.enqueue()
        with patch.object(gates, "_database_identity", side_effect=((1,2),(1,3))):
            with self.assertRaises(PermissionError):
                self.control(0, Event.PAUSE)
        self.assertEqual(self.page()[0].revision, 0)

    def test_final_revision_reserved_for_safe_stop(self):
        self.enqueue()
        # Deliberate synthetic metadata at the revision boundary.
        self.db.execute("UPDATE seeding_plans SET revision=?", (queue.MAX_REVISION-1,))
        self.db.commit()
        with self.assertRaises(RuntimeError):
            self.control(queue.MAX_REVISION-1, Event.PAUSE)
        plan = self.control(queue.MAX_REVISION-1, Event.CANCEL)
        self.assertEqual((plan.state,plan.revision), (State.CANCELLED,queue.MAX_REVISION))

    def test_schema_identity_and_history_atomicity(self):
        self.enqueue()
        self.db.execute("INSERT INTO seeding_history VALUES(?,?,?,?,?)",
                        (ID, 1, "proposed", "pause", "paused"))
        self.db.commit()
        self.db.execute("BEGIN IMMEDIATE")
        with self.assertRaises(sqlite3.IntegrityError):
            queue.apply_event(self.db, ID, 0, Event.CANCEL)
        self.db.commit()
        self.assertEqual((self.page()[0].state,self.page()[0].revision), (State.PROPOSED,0))
        with closing(sqlite3.connect(":memory:")) as foreign:
            foreign.execute("CREATE TABLE other(value)")
            with self.assertRaises(RuntimeError):
                queue.initialize(foreign)
            self.assertEqual(foreign.execute("PRAGMA application_id").fetchone()[0],0)
        self.db.execute("CREATE TABLE unexpected(value)")
        self.db.commit()
        with self.assertRaises(RuntimeError):
            self.page()


if __name__ == "__main__":
    unittest.main()
