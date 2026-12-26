import hashlib
import os
from pathlib import Path
import sqlite3
import select
from contextlib import closing
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_guardian as gates
from nexus.library_acquisition_state import Event, State
from nexus.library_quarantine_worker import WorkerBusy


SOURCE = hashlib.sha256(b"fixture source record").hexdigest()
POLICY = hashlib.sha256(b"fixture policy record").hexdigest()
OTHER = hashlib.sha256(b"another record").hexdigest()
ID = "a" * 32
STOP = lambda: False
ACTIONS = {gates.ENQUEUE, gates.READ, gates.CONTROL, gates.RECOVER,
           "guardian.stop", "guardian.resume"}


class QueueTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.directory = self.root / "acquisition"
        self.directory.mkdir(mode=0o700)
        self.path = self.directory / "queue.sqlite"
        self.db = sqlite3.connect(self.path, timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.guardian = RuntimeGuardian(self.root / "guardian.sqlite",
                                       Policy(allowed=frozenset(ACTIONS)))

    def enqueue(self, request_id=ID, *, policy=POLICY, guardian=None, cancelled=STOP):
        return gates.guarded_enqueue(guardian or self.guardian, self.db, request_id,
            queue.Protocol.HTTPS, SOURCE, policy, 4096, cancelled=cancelled)

    def control(self, revision, event):
        return gates.guarded_control(self.guardian, self.db, ID, revision, event, cancelled=STOP)

    def recover(self, revision, fd=None):
        return gates.guarded_recover(self.guardian, self.db, self.fd if fd is None else fd,
                                     ID, revision, cancelled=STOP)

    def page(self, **kwargs):
        return gates.guarded_page(self.guardian, self.db, cancelled=STOP, **kwargs)

    def internal(self, revision, event):
        # Synthetic worker metadata only; R2 has no guarded launch.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            job = queue.apply_event(self.db, ID, revision, event)
            self.db.commit()
            return job
        except BaseException:
            self.db.rollback()
            raise

    def test_real_disk_restart_and_idempotency(self):
        job = self.enqueue()
        self.control(0, Event.PAUSE)
        self.db.close()
        self.db = sqlite3.connect(self.path, timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        same = self.enqueue()
        self.assertEqual(same.sequence, job.sequence)
        self.assertEqual((same.state, same.revision), (State.PAUSED, 1))
        self.assertEqual(self.control(1, Event.REQUEUE).state, State.QUEUED)
        self.assertEqual([x[0] for x in self.db.execute(
            "SELECT event FROM acquisition_history ORDER BY revision")], ["pause", "requeue"])
        self.assertTrue(self.guardian.audit(action=gates.ENQUEUE))

    def test_idempotency_conflict_and_invalid_metadata(self):
        self.enqueue()
        with self.assertRaises(RuntimeError):
            self.enqueue(policy=OTHER)
        for request_id, protocol, source, policy, budget in (
            ("https://secret.invalid", queue.Protocol.HTTPS, SOURCE, POLICY, 1),
            (ID, "https", SOURCE, POLICY, 1),
            (ID, queue.Protocol.HTTPS, "https://secret.invalid", POLICY, 1),
            (ID, queue.Protocol.HTTPS, SOURCE, "secret", 1),
            (ID, queue.Protocol.HTTPS, SOURCE, POLICY, True),
            (ID, queue.Protocol.HTTPS, SOURCE, POLICY, 0),
            (ID, queue.Protocol.HTTPS, SOURCE, POLICY, 2**63),
        ):
            with self.subTest(request_id=request_id, protocol=protocol, budget=budget):
                with self.assertRaises(ValueError):
                    gates.guarded_enqueue(self.guardian, self.db, request_id, protocol,
                                         source, policy, budget, cancelled=STOP)
        self.assertEqual(len(self.page()), 1)

    def test_bounded_fifo_pages_and_capacity(self):
        with patch.object(queue, "MAX_JOBS", 3):
            first = self.enqueue("f" * 32)
            second = self.enqueue("0" * 32)
            third = self.enqueue("b" * 32)
            self.assertEqual(self.page(limit=2), (first, second))
            self.assertEqual(self.page(after=second.sequence, limit=2), (third,))
            self.assertEqual(self.enqueue("f" * 32), first)
            with self.assertRaises(RuntimeError):
                self.enqueue("c" * 32)
        self.assertEqual(self.page(state=State.QUEUED), (first, second, third))
        for args in ({"limit": 129}, {"limit": True}, {"after": -1}, {"state": "queued"}):
            with self.assertRaises(ValueError):
                self.page(**args)

    def test_denial_independent_permissions_and_stopped(self):
        read_only = RuntimeGuardian(self.root / "read.sqlite",
                                    Policy(allowed=frozenset({gates.READ})))
        with self.assertRaises(PermissionError):
            self.enqueue(guardian=read_only)
        self.assertEqual(gates.guarded_page(read_only, self.db, cancelled=STOP), ())
        self.enqueue()
        with self.assertRaises(PermissionError):
            gates.guarded_control(read_only, self.db, ID, 0, Event.CANCEL, cancelled=STOP)
        self.guardian.set_stopped(True)
        with self.assertRaises(PermissionError):
            self.page()
        self.guardian.set_stopped(False)
        self.assertEqual(self.page()[0].state, State.QUEUED)

    def test_cancelled_before_and_during_transaction(self):
        with self.assertRaises(InterruptedError):
            self.enqueue(cancelled=lambda: True)
        calls = iter((False, False, True))
        with self.assertRaises(InterruptedError):
            self.enqueue(cancelled=lambda: next(calls))
        self.assertEqual(self.page(), ())
        self.assertFalse(self.db.in_transaction)

    def test_revocation_between_authorization_and_publication(self):
        authorize = gates._authorize
        def revoke(guardian, actions):
            epoch = authorize(guardian, actions)
            guardian.set_stopped(True)
            return epoch
        with patch.object(gates, "_authorize", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.enqueue()
        self.assertFalse(self.db.in_transaction)
        self.guardian.set_stopped(False)
        self.assertEqual(self.page(), ())

    def test_stale_cas_on_independent_connection(self):
        self.enqueue()
        with closing(sqlite3.connect(self.path, timeout=.15)) as other:
            gates.guarded_control(self.guardian, other, ID, 0, Event.PAUSE, cancelled=STOP)
        with self.assertRaises(RuntimeError):
            self.control(0, Event.CANCEL)
        self.assertEqual(self.page()[0].state, State.PAUSED)
        self.assertEqual(self.db.execute("SELECT count(*) FROM acquisition_history").fetchone()[0], 1)

    def test_history_failure_rolls_back_even_if_caller_catches(self):
        self.enqueue()
        self.db.execute("INSERT INTO acquisition_history VALUES(?,?,?,?,?)",
                        (ID, 1, "queued", "pause", "paused"))
        self.db.commit()
        self.db.execute("BEGIN IMMEDIATE")
        with self.assertRaises(sqlite3.IntegrityError):
            queue.apply_event(self.db, ID, 0, Event.CANCEL)
        self.db.commit()
        self.assertEqual((self.page()[0].state, self.page()[0].revision), (State.QUEUED, 0))

    def test_control_never_launches_or_confirms_and_active_requires_owner(self):
        self.enqueue()
        for event in (Event.START, Event.TRANSFER_FINISHED, Event.QUARANTINE_CONFIRMED, "cancel"):
            with self.assertRaises(PermissionError):
                self.control(0, event)
        self.internal(0, Event.START)
        for event in (Event.CANCEL, Event.PAUSE):
            with self.assertRaises(PermissionError):
                self.control(1, event)
        self.internal(1, Event.TRANSFER_FINISHED)
        with self.assertRaises(PermissionError):
            self.internal(2, Event.QUARANTINE_CONFIRMED)
        self.assertEqual(self.page()[0].state, State.VERIFYING)
        self.assertEqual(self.recover(2).state, State.INTERRUPTED)
        self.assertEqual(self.control(3, Event.REQUEUE).state, State.QUEUED)

    def test_recovery_requires_matching_directory_and_idle_worker(self):
        self.enqueue()
        self.internal(0, Event.START)
        wrong = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with self.assertRaises(PermissionError):
                self.recover(1, wrong)
        finally:
            os.close(wrong)
        child = subprocess.Popen([sys.executable, "-c",
            "import os,sys; from nexus.library_quarantine_worker import worker_lease;"
            "fd=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY);"
            "\nwith worker_lease(fd):\n print('locked',flush=True);sys.stdin.read(1)",
            str(self.directory)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertTrue(select.select([child.stdout], [], [], 5)[0], "Worker lock timeout")
            self.assertEqual(child.stdout.readline().strip(), "locked")
            with self.assertRaises(WorkerBusy):
                self.recover(1)
            self.assertEqual(self.page()[0].state, State.TRANSFERRING)
        finally:
            try:
                child.communicate(input="x", timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
        self.assertEqual(self.recover(1).state, State.INTERRUPTED)
        with self.assertRaises(RuntimeError):
            self.recover(1)

    def test_revision_budget_reserves_terminal_stop(self):
        self.enqueue()
        self.db.execute("UPDATE acquisition_jobs SET revision=255 WHERE request_id=?", (ID,))
        self.db.commit()
        with self.assertRaises(RuntimeError):
            self.internal(255, Event.START)
        self.assertEqual(self.control(255, Event.CANCEL).revision, 256)

    def test_sqlite_writer_contention_preserves_metadata(self):
        self.enqueue()
        with closing(sqlite3.connect(self.path, timeout=.15)) as other:
            other.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError):
                self.control(0, Event.CANCEL)
            other.rollback()
        self.assertEqual(self.page()[0].state, State.QUEUED)
        self.assertEqual(self.db.execute("SELECT count(*) FROM acquisition_history").fetchone()[0], 0)

    def test_recovery_denied_without_guardian_permission(self):
        self.enqueue()
        self.internal(0, Event.START)
        limited = RuntimeGuardian(self.root / "limited.sqlite",
                                  Policy(allowed=frozenset({gates.CONTROL})))
        with self.assertRaises(PermissionError):
            gates.guarded_recover(limited, self.db, self.fd, ID, 1, cancelled=STOP)
        self.assertEqual(self.page()[0].state, State.TRANSFERRING)

    def test_wrong_schema_and_busy_timeout_fail_closed(self):
        with closing(sqlite3.connect(":memory:", timeout=.15)) as wrong:
            wrong.execute("CREATE TABLE unrelated(x)")
            with self.assertRaises(RuntimeError):
                queue.initialize(wrong)
        self.db.execute("CREATE TABLE unexpected(x)")
        with self.assertRaises(RuntimeError):
            self.enqueue()
        self.db.execute("DROP TABLE unexpected")
        self.db.execute("PRAGMA busy_timeout=251")
        with self.assertRaises(ValueError):
            self.enqueue()
        self.db.execute("PRAGMA busy_timeout=150")
        self.assertEqual(self.page(), ())


if __name__ == "__main__":
    unittest.main()
