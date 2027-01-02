"""Shared emergency stop under real SQLite contention, disposable stores only."""
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import open_guardian, provision_guardian


CONTROL = Policy(frozenset({"guardian.stop", "guardian.resume"}))
READ = Policy(frozenset({"projects.read"}), frozenset({"local_update.validate"}))


class SharedStopRecoveryTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        source, self.security = root / "source", root / "security"
        for directory in (source, self.security):
            directory.mkdir(mode=0o700)
        legacy = source / "fixture.db"
        legacy.touch(mode=0o600)
        RuntimeGuardian(legacy, CONTROL)
        self.owner = provision_guardian(self.security, legacy, CONTROL, confirmed_quiesced=True)
        self.owner.set_stopped(False)
        self.reader = open_guardian(self.security, READ)
        self.initial = self.owner.stop_generation()

    def controls(self):
        with closing(sqlite3.connect(self.owner.path)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            return db.execute("SELECT action,decision FROM guardian_audit WHERE id>? "
                              "AND action IN ('guardian.stop','guardian.resume') ORDER BY id",
                              (self.initial,)).fetchall()

    def pending_stop(self):
        with closing(sqlite3.connect(self.owner.path)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            with self.assertLogs("nexus.guardian", level="WARNING") as logs:
                self.owner.set_stopped(True)
            self.assertIn("sqlite_code=5", logs.output[-1])
            self.assertTrue(self.reader.status()["stopped"])
            writer.rollback()
        self.assertEqual(self.controls(), [])
        self.assertEqual(self.reader.stop_generation(), self.initial)

    def test_transient_busy_retries_before_returning(self):
        persist = self.owner._persist_state
        with closing(sqlite3.connect(self.owner.path)) as blocker:
            # A reader delays COMMIT, including rollback of the first audit insert.
            blocker.execute("BEGIN")
            blocker.execute("SELECT * FROM guardian_state").fetchall()

            def release_after_attempt(action, stopped):
                try:
                    persist(action, stopped)
                finally:
                    blocker.rollback()

            with patch.object(self.owner, "_persist_state", release_after_attempt):
                self.owner.set_stopped(True)
        self.assertGreater(self.reader.stop_generation(), self.initial)
        self.assertTrue(self.reader.status()["stopped"])
        self.assertEqual(self.controls(), [("guardian.stop", "allow")])
        self.owner.set_stopped(False)
        self.assertEqual(self.controls(), [("guardian.stop", "allow"), ("guardian.resume", "allow")])

    def check_reopen(self):
        epoch = self.reader.epoch
        grant = self.reader.approve("local_update.validate", "candidate")
        self.pending_stop()
        peer = open_guardian(self.security, READ)
        with self.assertRaises(PermissionError):
            peer.require("projects.read")
        with self.assertRaises(PermissionError):
            peer.set_stopped(False)
        self.assertEqual(self.controls(), [])
        reopened = open_guardian(self.security, CONTROL)
        reopened.set_stopped(False)
        self.assertEqual(self.controls(), [("guardian.stop", "allow"), ("guardian.resume", "allow")])
        self.assertFalse(self.reader.status()["stopped"])
        self.assertGreater(self.reader.stop_generation(), self.initial)
        with self.assertRaises(PermissionError):
            self.reader.require("local_update.validate", scope="candidate", approval=grant)
        with self.assertRaises(PermissionError):
            with self.reader.authorized_publication(epoch, ("projects.read",)):
                self.fail("stale publication")
        self.reader.require("projects.read")

    def test_marker_reconciled_on_explicit_resume_after_reopen(self):
        self.check_reopen()

    def test_marker_reconciled_in_wal(self):
        with closing(sqlite3.connect(self.owner.path)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        self.check_reopen()

    def test_marker_outlives_controller_and_busy_resume(self):
        with closing(sqlite3.connect(self.owner.path)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            subprocess.run([sys.executable, "-I", "-c",
                            "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
                            "from nexus.guardian import Policy; "
                            "from nexus.guardian_storage import open_guardian; "
                            "g = open_guardian(Path(sys.argv[2]), Policy(frozenset({'guardian.stop'}))); "
                            "g.set_stopped(True)",
                            str(Path(__file__).resolve().parents[1]), str(self.security)],
                           check=True, timeout=15)
            self.assertTrue(self.reader.status()["stopped"])
            with self.assertRaises(sqlite3.OperationalError):
                self.owner.set_stopped(False)
            writer.rollback()
        self.assertEqual(self.controls(), [])
        self.assertTrue(self.reader.status()["stopped"])
        self.owner.set_stopped(False)
        self.assertEqual(self.controls(), [("guardian.stop", "allow"), ("guardian.resume", "allow")])

    def test_normal_stop_and_repeated_resume_do_not_invent_stops(self):
        self.owner.set_stopped(True)
        self.owner.set_stopped(False)
        self.owner.set_stopped(False)
        self.assertEqual(self.controls(), [("guardian.stop", "allow"), ("guardian.resume", "allow"),
                                           ("guardian.resume", "allow")])

    def test_failed_resume_rolls_back_both_events_and_preserves_stop(self):
        self.pending_stop()
        audit = self.owner._audit

        def fail_resume(db, action, decision):
            if action == "guardian.resume":
                self.assertEqual(db.execute("SELECT action FROM guardian_audit ORDER BY id DESC "
                                            "LIMIT 1").fetchone(), ("guardian.stop",))
                raise sqlite3.OperationalError("synthetic failure")
            return audit(db, action, decision)

        with patch.object(self.owner, "_audit", fail_resume), self.assertRaises(sqlite3.OperationalError):
            self.owner.set_stopped(False)
        self.assertEqual(self.controls(), [])
        self.assertTrue(open_guardian(self.security, READ).status()["stopped"])
        self.owner.set_stopped(False)
        self.assertEqual(self.controls(), [("guardian.stop", "allow"), ("guardian.resume", "allow")])

    def test_non_busy_error_does_not_retry_or_log_private_details(self):
        with patch.object(self.owner, "_persist_state", side_effect=sqlite3.OperationalError(
                "private data")) as persist, self.assertLogs("nexus.guardian") as logs:
            self.owner.set_stopped(True)
        self.assertEqual(persist.call_count, 1)
        self.assertNotIn("private data", str(logs.output))
        self.assertTrue(self.reader.status()["stopped"])

    def test_unsafe_marker_cannot_create_stop_evidence_or_resume(self):
        self.owner._stop_path.symlink_to(self.owner.path)
        with self.assertRaises(PermissionError):
            self.owner.set_stopped(False)
        self.assertTrue(self.reader.status()["stopped"])
        self.assertEqual(self.controls(), [])
