"""R6 cross-component tests using real files, Guardian and SQLite."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_quarantine_guardian import STAGE, SCAN, REVIEW, RELEASE
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects, guarded_stage_copy
from nexus.library_quarantine_recovery import reconcile, AUDIT
from nexus.library_quarantine_review import (
    initialize_reviews, guarded_review, guarded_evaluate_release, ReviewIntent, Blocker,
)
from nexus.library_quarantine_worker import worker_lease, WorkerBusy
from nexus.library_scanner_evidence_store import initialize_evidence
from nexus.library_scanner_contract import Evidence, Verdict
from nexus.library_scanner_admission import admission, AdmissionUnavailable
from nexus import library_scanner_workflow as workflow


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.private = self.root/"objects"
        self.private.mkdir(mode=0o700)
        self.runtime = self.root/"runtime"
        self.runtime.mkdir(mode=0o700)
        self.fd = os.open(self.private, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        initialize_objects(self.db)
        initialize_evidence(self.db)
        initialize_reviews(self.db)
        self.guardian = RuntimeGuardian(self.root/"guardian.sqlite",
            Policy(allowed=frozenset({STAGE, SCAN, REVIEW, RELEASE, AUDIT,
                                     "guardian.stop", "guardian.resume"})))
        self.source = self.root/"source"
        self.data = b"NEXUS integration harmless fixture"
        self.source.write_bytes(self.data)
        with self.source.open("rb") as source:
            self.item = guarded_stage_copy(self.guardian,self.db,source.fileno(),self.fd,
                "fixture",max_bytes=1024,reserve_bytes=0,cancelled=lambda:False)
        self.name = self.db.execute("SELECT object_name FROM quarantine_objects").fetchone()[0]
        self.path = self.private/self.name
        self.kw = dict(policy_id="integration",max_bytes=1024,cancelled=lambda:False)

    def state(self):
        return self.db.execute("SELECT state,revision FROM quarantine_items WHERE id=?",(self.item,)).fetchone()

    def evidence_count(self):
        return self.db.execute("SELECT count(*) FROM quarantine_evidence").fetchone()[0]

    def scanner(self, fd, *, sha256,size,policy_id,cancelled):
        self.assertEqual(os.pread(fd,size,0),self.data)
        return Evidence(Verdict.SUSPICIOUS,sha256,size,"fixture","1","1",policy_id)

    def scan(self, scanner=None):
        return workflow.run_scan(self.guardian,self.db,self.fd,self.item,0,
            scanner=scanner or self.scanner,**self.kw)

    def recover(self):
        with patch.object(workflow,"admission",lambda:admission(self.runtime)):
            return workflow.recover_interrupted_scan(self.guardian,self.db,self.item,1,
                directory_fd=self.fd,cancelled=lambda:False)

    def assert_unpublished(self):
        self.assertEqual(self.state(),("scanning",1))
        self.assertEqual(self.evidence_count(),0)

    def test_end_to_end_review_release_blocked(self):
        self.assertEqual(self.scan()[0].value,"suspicious")
        receipt=guarded_review(self.guardian,self.db,self.fd,self.item,2,
            intent=ReviewIntent.REQUEST_RELEASE,**self.kw)
        result=guarded_evaluate_release(self.guardian,self.db,self.fd,self.item,2,
            review_id=receipt.review_id,**self.kw)
        self.assertFalse(result.allowed)
        self.assertEqual(result.blocker,Blocker.SUSPICIOUS)
        self.assertEqual(self.state(),("suspicious",2))
        self.assertEqual(self.evidence_count(),1)
        self.assertEqual(self.path.read_bytes(),self.data)
        self.assertEqual(self.source.read_bytes(),self.data)
        audit=reconcile(self.guardian,self.db,self.fd,cancelled=lambda:False)
        self.assertTrue(all(not entries for entries in audit.values()))

    def test_same_bytes_replacement_refused(self):
        def adapter(fd,**kw):
            result=self.scanner(fd,**kw)
            substitute=self.private/uuid4().hex
            substitute.write_bytes(self.data)
            substitute.chmod(0o600)
            substitute.replace(self.path)
            return result
        with self.assertRaises(RuntimeError):
            self.scan(adapter)
        self.assert_unpublished()

    def test_database_mapping_swap_refused(self):
        def adapter(fd,**kw):
            result=self.scanner(fd,**kw)
            new=uuid4().hex
            target=self.private/new
            target.write_bytes(self.data)
            target.chmod(0o600)
            with self.db:
                self.db.execute("UPDATE quarantine_objects SET object_name=? WHERE item_id=?",(new,self.item))
            return result
        with self.assertRaises(RuntimeError):
            self.scan(adapter)
        self.assert_unpublished()

    def test_mapping_change_during_publication_rolls_back(self):
        new=uuid4().hex
        target=self.private/new
        target.write_bytes(self.data)
        target.chmod(0o600)
        self.db.execute(f"""CREATE TRIGGER mapping_change AFTER INSERT ON quarantine_evidence
            BEGIN UPDATE quarantine_objects SET object_name='{new}' WHERE item_id=NEW.item_id; END""")
        with self.assertRaises(RuntimeError):
            self.scan()
        self.assert_unpublished()
        self.assertEqual(self.db.execute("SELECT object_name FROM quarantine_objects").fetchone()[0],self.name)

    def test_recovery_cannot_race_live_scan(self):
        def adapter(fd,**kw):
            with self.assertRaises(WorkerBusy):
                self.recover()
            with self.assertRaises(WorkerBusy):
                reconcile(self.guardian,self.db,self.fd,cancelled=lambda:False)
            with self.source.open("rb") as source:
                with self.assertRaises(WorkerBusy):
                    guarded_stage_copy(self.guardian,self.db,source.fileno(),self.fd,
                        "another-fixture",max_bytes=1024,reserve_bytes=0,cancelled=lambda:False)
            return self.scanner(fd,**kw)
        self.scan(adapter)
        self.assertEqual(self.state(),("suspicious",2))

    def test_interruption_and_retained_admission(self):
        def interrupted(*args,**kw):
            raise InterruptedError("fixture")
        with self.assertRaises(InterruptedError):
            self.scan(interrupted)
        self.assert_unpublished()
        with admission(self.runtime) as lease:
            lease.begin("nexus-scan-"+"a"*32+".service")
        with self.assertRaises(AdmissionUnavailable):
            self.recover()
        self.assert_unpublished()
        # Only the isolated fixture, not a real scanner marker, is reset here.
        from nexus.library_scanner_recovery import guarded_recover_admission, RECOVER
        from nexus import library_scanner_recovery
        recovery_guardian=RuntimeGuardian(self.root/"recovery.sqlite",Policy(allowed=frozenset({RECOVER})))
        with patch.object(library_scanner_recovery,"_safe_to_reconcile",return_value=True):
            guarded_recover_admission(recovery_guardian,"nexus-scan-"+"a"*32+".service",
                cancelled=lambda:False,runtime=self.runtime)
        self.recover()
        self.assertEqual(self.state(),("inconclusive",2))
        self.assertEqual(self.evidence_count(),0)

    def test_revocation_never_publishes(self):
        def adapter(fd,**kw):
            result=self.scanner(fd,**kw)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            return result
        with self.assertRaises(InterruptedError):
            self.scan(adapter)
        self.assert_unpublished()
        self.recover()
        self.assertEqual(self.state(),("inconclusive",2))

    def test_cross_process_directory_lock(self):
        script="""import os,sys
from nexus.library_quarantine_worker import worker_lease,WorkerBusy
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY)
try:
    with worker_lease(fd):
        sys.exit(3)
except WorkerBusy:
    sys.exit(0)
"""
        with worker_lease(self.fd):
            result=subprocess.run([sys.executable,"-c",script,str(self.private)],timeout=5)
            self.assertEqual(result.returncode,0)
        with worker_lease(self.fd):
            pass

    def test_advisory_audit_flags_hardlinks(self):
        alias=self.private/uuid4().hex
        os.link(self.path,alias)
        result=reconcile(self.guardian,self.db,self.fd,cancelled=lambda:False)
        self.assertIn(self.name,result["unexpected"])
        self.assertIn(alias.name,result["unexpected"])
        self.assertIn(self.name,result["not_observed"])
        self.assertEqual(self.path.read_bytes(),self.data)


if __name__=="__main__":
    unittest.main()
