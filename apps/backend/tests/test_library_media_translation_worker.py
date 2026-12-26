import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_media_translation_progress as p
from nexus import library_media_translation_worker as w
from nexus import library_media_translation as t
from nexus.library_media_translation_artifacts import DIGEST
from nexus.library_quarantine_worker import WorkerBusy
from test_library_media_translation_progress import SOURCE, INPUTS, response, NO


class TranslationWorkerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.root = root
        private = root/"queue"
        private.mkdir(mode=0o700)
        self.path = private/"progress.sqlite"
        self.db = sqlite3.connect(self.path, timeout=.1)
        self.path.chmod(0o600)
        self.addCleanup(lambda: self.db.close())
        self.fd = os.open(private, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.actions = frozenset((*w.ACTIONS, p.CREATE, "guardian.stop", "guardian.resume"))
        self.guardian = RuntimeGuardian(root/"guardian.sqlite", Policy(self.actions))
        self.inputs = dict(INPUTS, profile=t.TranslationProfile("a"*64,DIGEST))
        self.plan = p.plan(SOURCE, **self.inputs)
        p.initialize(self.db)
        p.guarded_create(self.guardian,self.db,SOURCE,cancelled=NO,**self.inputs)
        self.calls = []

    def run_batch(self, i, runner=None, **kwargs):
        if runner is None:
            runner = self.runner
        return w.guarded_execute_batch(self.guardian,self.db,self.fd,SOURCE,
            expected_revision=i,run_fixture=runner,**dict(self.inputs,cancelled=NO,**kwargs))

    def runner(self, prepared, stop, deadline):
        self.assertFalse(stop())
        batch = next(b for b in self.plan.batches if b.wire_sha256 == prepared.wire_sha256)
        self.calls.append(batch.first)
        return w.Response(prepared.wire_sha256,200,response(batch))

    def inspect(self):
        return p.guarded_inspect(self.guardian,self.db,SOURCE,cancelled=NO,**self.inputs)

    def test_exact_resume_no_replay_after_reopen(self):
        self.assertEqual(self.run_batch(0).completed,1)
        self.db.close()
        self.db = sqlite3.connect(self.path,timeout=.1)
        with self.assertRaises(ValueError):
            self.run_batch(0)
        self.run_batch(1)
        self.run_batch(2)
        with self.assertRaises(ValueError):
            self.run_batch(3)
        self.assertEqual(self.calls,[1,5,9])
        progress, review = self.inspect()
        self.assertEqual(progress.completed,3)
        self.assertEqual(review.derivative.source_sha256,t._digest(SOURCE))

    def test_denied_stale_and_wrong_model_before_runner(self):
        with self.assertRaises(ValueError):
            self.run_batch(1)
        with self.assertRaises(PermissionError):
            self.run_batch(0,profile=INPUTS["profile"])
        self.guardian = RuntimeGuardian(self.root/"restricted.sqlite",
            Policy(frozenset({p.INSPECT,p.CHECKPOINT})))
        with self.assertRaises(PermissionError):
            self.run_batch(0)
        self.assertEqual(self.calls,[])

    def test_stop_resume_invalidates_old_epoch(self):
        def runner(prepared, stop, deadline):
            result = self.runner(prepared,stop,deadline)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            self.assertTrue(stop())
            return result
        with self.assertRaises(InterruptedError):
            self.run_batch(0,runner)
        self.assertEqual(self.inspect()[0].completed,0)
        self.assertEqual(self.run_batch(0).completed,1)

    def test_timeout_and_failure_do_not_commit(self):
        clock = [0]
        def late(prepared,stop,deadline):
            result = self.runner(prepared,stop,deadline)
            clock[0] = deadline+1
            self.assertTrue(stop())
            return result
        with patch.object(w,"monotonic",side_effect=lambda:clock[0]):
            with self.assertRaises(InterruptedError):
                self.run_batch(0,late)
        self.assertEqual(self.inspect()[0].completed,0)
        def bad(prepared,stop,deadline):
            raise RuntimeError("Synthetic failure")
        with self.assertRaises(RuntimeError):
            self.run_batch(0,bad)
        self.assertEqual(self.inspect()[0].completed,0)
        for output in (w.Response("f"*64,200,b"{}"),w.Response(self.plan.batches[0].wire_sha256,500,b"{}")):
            with self.assertRaises(ValueError):
                self.run_batch(0,lambda *_:output)
        self.assertEqual(self.run_batch(0).completed,1)

    def test_real_competing_process_lease(self):
        code = """
import os, sys
from nexus.library_quarantine_worker import worker_lease, WorkerBusy
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY)
try:
    with worker_lease(fd):
        raise AssertionError("unexpected admission")
except WorkerBusy:
    sys.exit(77)
"""
        def runner(prepared,stop,deadline):
            result = subprocess.run([sys.executable,"-c",code,str(self.path.parent)],timeout=10)
            self.assertEqual(result.returncode,77)
            return self.runner(prepared,stop,deadline)
        self.run_batch(0,runner)
        self.run_batch(1)

    def test_unsafe_db_and_busy_preflight(self):
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):
            self.run_batch(0)
        self.path.chmod(0o600)
        self.db.execute("PRAGMA busy_timeout=500")
        with self.assertRaises(RuntimeError):
            self.run_batch(0)
        self.db.execute("PRAGMA busy_timeout=100")
        from nexus.library_quarantine_worker import worker_lease
        with worker_lease(self.fd), self.assertRaises(WorkerBusy):
            self.run_batch(0)
        self.assertEqual(self.calls,[])
        self.run_batch(0)

if __name__ == "__main__":
    unittest.main()
