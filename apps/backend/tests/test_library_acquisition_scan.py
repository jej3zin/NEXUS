"""Receipt binding tests with real Guardian, SQLite and sealed files."""
from dataclasses import replace
import hashlib
import os
import unittest
from unittest.mock import patch

import test_library_acquisition_handoff as fixtures
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_scan as scan
from nexus import library_acquisition_storage as storage
from nexus import library_acquisition_http as http
from nexus import library_acquisition_torrent as bt
from nexus.library_quarantine_guardian import STAGE, SCAN, REVIEW, RELEASE
from nexus.library_quarantine_review import (
    initialize_reviews, guarded_review, guarded_evaluate_release, ReviewIntent,
)
from nexus.library_quarantine_worker import worker_lease, WorkerBusy
from nexus.library_scanner_contract import Evidence,Verdict
from nexus.library_scanner_evidence_store import initialize_evidence

ID=fixtures.ID
STOP=fixtures.STOP
ACTIONS={gates.ENQUEUE,gates.CONTROL,storage.STORAGE,handoff.HANDOFF,STAGE,
         gates.READ,SCAN,REVIEW,RELEASE,http.QUALIFY,"guardian.stop","guardian.resume"}


class AcquisitionScanTests(unittest.TestCase):
    # Reuse setup and staging helpers, not the other suite's test methods.
    make_guardian=fixtures.HandoffTests.make_guardian
    start=fixtures.HandoffTests.start
    append=fixtures.HandoffTests.append
    run_handoff=fixtures.HandoffTests.run_handoff

    def setUp(self):
        fixtures.HandoffTests.setUp(self)
        self.guardian=self.make_guardian(ACTIONS)
        initialize_evidence(self.qdb)
        initialize_reviews(self.qdb)
        self.calls=0

    def stage(self,request_id=ID,body=fixtures.HTTP_BODY):
        self.start(request_id)
        self.append(body,request_id)
        return self.run_handoff(request_id=request_id)

    def scanner(self,fd,*,sha256,size,policy_id,cancelled):
        self.calls+=1
        self.assertEqual(hashlib.sha256(os.pread(fd,size,0)).hexdigest(),sha256)
        self.assertFalse(cancelled())
        return Evidence(Verdict.SUSPICIOUS,sha256,size,"fixture","1","1",policy_id)

    def scan(self,receipt,revision=0,**options):
        kwargs=dict(scanner=self.scanner,policy_id="r7c",max_bytes=1024*1024,cancelled=STOP)
        kwargs.update(options)
        return scan.guarded_scan_acquisition(self.guardian,self.db,self.db_fd,self.qdb,self.q_fd,
            receipt,revision,**kwargs)

    def state(self,receipt):
        return self.qdb.execute("SELECT state,revision FROM quarantine_items WHERE id=?",
            (receipt.item_id,)).fetchone()

    def evidence(self):
        return self.qdb.execute("SELECT item_id,sha256,size,verdict FROM quarantine_evidence").fetchall()

    def test_exact_confirmed_receipt_then_review_blocked(self):
        r=self.stage()
        self.assertEqual(self.scan(r)[0].value,"suspicious")
        self.assertEqual(self.evidence(),[(r.item_id,r.sha256,r.size,"suspicious")])
        self.assertEqual(queue._get(self.db,ID).revision,r.revision)
        self.assertEqual((self.partial/(ID+".partial")).read_bytes(),fixtures.HTTP_BODY)
        kw=dict(policy_id="r7c",max_bytes=1024*1024,cancelled=STOP)
        review=guarded_review(self.guardian,self.qdb,self.q_fd,r.item_id,2,
            intent=ReviewIntent.REQUEST_RELEASE,**kw)
        self.assertFalse(guarded_evaluate_release(self.guardian,self.qdb,self.q_fd,
            r.item_id,2,review_id=review.review_id,**kw).allowed)
        with self.assertRaises(RuntimeError):
            self.scan(r)
        self.assertEqual(self.calls,1)

    def test_torrent_receipt_same_gate(self):
        self.source=bt.Fixture(fixtures.torrent(),hashlib.sha256(fixtures.BT_BODY).hexdigest(),
                               fixtures.PEER,len(fixtures.BT_BODY))
        self.policy=None
        r=self.stage(body=fixtures.BT_BODY)
        self.assertEqual(self.scan(r)[0].value,"suspicious")

    def test_spoofed_receipt_same_hash_different_request(self):
        first=self.stage()
        second=self.stage("b"*32)
        for forged in (replace(first,item_id=second.item_id),
                       replace(first,revision=first.revision-1),
                       replace(first,sha256="0"*64),
                       replace(first,size=first.size+1)):
            with self.subTest(receipt=forged), self.assertRaises(PermissionError):
                self.scan(forged)
        self.assertEqual(self.state(first),("pending",0))
        self.assertEqual(self.state(second),("pending",0))
        self.assertEqual(self.calls,0)
        self.assertFalse(self.evidence())

    def test_independent_permissions_and_cooperative_leases(self):
        r=self.stage()
        for action in (gates.READ,SCAN):
            self.guardian=self.make_guardian(ACTIONS-{action})
            with self.assertRaises((PermissionError,RuntimeError)):
                self.scan(r)
        self.guardian=self.make_guardian(ACTIONS)
        for fd in (self.db_fd,self.q_fd):
            with worker_lease(fd),self.assertRaises(WorkerBusy):
                self.scan(r)
        self.assertEqual(self.state(r),("pending",0))
        self.assertEqual(self.calls,0)

    def test_missing_history(self):
        r=self.stage()
        with self.db:
            self.db.execute("DELETE FROM acquisition_history WHERE request_id=? AND revision=?",
                (ID,r.revision))
        with self.assertRaises(PermissionError):
            self.scan(r)
        self.assertEqual(self.state(r),("pending",0))
        self.assertEqual(self.calls,0)

    def test_wrong_target_directory(self):
        r=self.stage()
        other=self.root/"other"
        other.mkdir(mode=0o700)
        fd=os.open(other,os.O_RDONLY|os.O_DIRECTORY)
        try:
            with patch.object(self,"q_fd",fd),self.assertRaises(PermissionError):
                self.scan(r)
        finally:
            os.close(fd)
        self.assertEqual(self.state(r),("pending",0))
        self.assertEqual(self.calls,0)

    def test_changed_link_during_scan(self):
        r=self.stage()
        def scanner(*args,**kwargs):
            evidence=self.scanner(*args,**kwargs)
            with self.qdb:
                self.qdb.execute("UPDATE quarantine_acquisition_links SET binding=?",("0"*64,))
            return evidence
        with self.assertRaises(PermissionError):
            self.scan(r,scanner=scanner)
        self.assertEqual(self.state(r),("scanning",1))
        self.assertFalse(self.evidence())

    def test_changed_link_during_evidence_insert_rolls_back(self):
        r=self.stage()
        before=self.qdb.execute("SELECT binding FROM quarantine_acquisition_links").fetchone()
        self.qdb.execute("""CREATE TRIGGER change_link AFTER INSERT ON quarantine_evidence
            BEGIN UPDATE quarantine_acquisition_links SET binding='"""+"0"*64+"""'; END""")
        self.qdb.commit()
        with self.assertRaises(PermissionError):
            self.scan(r)
        self.assertEqual(self.state(r),("scanning",1))
        self.assertFalse(self.evidence())
        self.assertEqual(self.qdb.execute("SELECT binding FROM quarantine_acquisition_links").fetchone(),before)

    def test_revocation_even_if_resumed_does_not_publish(self):
        r=self.stage()
        def scanner(*args,**kwargs):
            evidence=self.scanner(*args,**kwargs)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            return evidence
        with self.assertRaises(InterruptedError):
            self.scan(r,scanner=scanner)
        self.assertEqual(self.state(r),("scanning",1))
        self.assertFalse(self.evidence())

    def test_cancelled_before_start(self):
        r=self.stage()
        with self.assertRaises(InterruptedError):
            self.scan(r,cancelled=lambda:True)
        self.assertEqual(self.state(r),("pending",0))
        self.assertEqual(self.calls,0)


if __name__=="__main__":
    unittest.main()
