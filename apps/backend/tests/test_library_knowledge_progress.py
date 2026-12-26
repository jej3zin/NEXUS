from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_inventory import InventoryEntry
from nexus.library_knowledge_preview import SourceClaim, preview
from nexus import library_knowledge_classification as c
from nexus import library_knowledge_reader as reader
from nexus import library_knowledge_progress as p
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

NO = lambda: False
ROOT = b"Library/Documents"
DATA = b"".join(b'{"text":"fixture %d"}\n' % i for i in range(10))
ALLOWED = frozenset({p.CREATE,p.CHECKPOINT,p.INSPECT,reader.READ,reader.PREVIEW,c.CLASSIFY,
                    "guardian.stop","guardian.resume"})
APPROVALS = frozenset({reader.ELIGIBILITY,c.REVIEW})


class ProgressTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.volume = self.folder/"volume"
        self.source = self.volume/"Library/Documents/fixture.jsonl"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(DATA)
        self.scope = reader.Scope("fixture-volume", str(self.volume), ROOT)
        self.private = self.folder/"queue"
        self.private.mkdir(mode=0o700)
        self.path = self.private/"progress.sqlite"
        self.db = sqlite3.connect(self.path, timeout=.1)
        self.path.chmod(0o600)
        self.addCleanup(lambda: self.db.close())
        self.fd = os.open(self.private, os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)
        self.guardian = self.guard("guardian")
        self.claim, self.preview, self.decisions, self.job = self.inputs()
        p.initialize(self.db,self.fd)

        @contextmanager
        def pin(uuid,mountpoint):
            self.assertEqual((uuid,mountpoint),(self.scope.uuid,self.scope.mountpoint))
            fd=os.open(mountpoint,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                yield fd
            finally:
                os.close(fd)
        for name,value in (("pin_volume",pin),
            ("mount_id_matches",lambda fd,path:path==self.volume),
            ("inspect_volume",lambda uuid,mount:{"status":"available"})):
            patcher=patch.object(reader,name,value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def guard(self,name,allowed=ALLOWED,approvals=APPROVALS):
        return RuntimeGuardian(self.folder/(name+".sqlite"),Policy(allowed,approvals))

    def inputs(self):
        info=self.source.stat()
        e=InventoryEntry(ROOT+b"/fixture.jsonl",info.st_size,info.st_mtime_ns,info.st_ino,info.st_ctime_ns)
        data=self.source.read_bytes()
        claim=SourceClaim(self.scope.uuid,ROOT,e,"jsonl",sha256(data).hexdigest(),"a"*64)
        candidate=preview(claim,data,cancelled=NO)
        classes=list(c.EvidenceClass)
        decisions=tuple(c.ClassDecision(i,h,classes[(i-1)%len(classes)])
                        for i,h in enumerate(candidate.record_sha256,1))
        return claim,candidate,decisions,p.plan(self.scope,claim,candidate,decisions)

    def source_token(self,g=None):
        return (g or self.guardian).approve(reader.ELIGIBILITY,self.scope.approval_scope(self.claim))

    def review_token(self,g=None):
        return (g or self.guardian).approve(c.REVIEW,c.approval_scope(self.preview,self.decisions))

    def create(self,*,g=None,source=None,review=None,cancelled=NO):
        g=g or self.guardian
        return p.guarded_create(g,self.db,self.fd,self.scope,self.claim,self.preview,self.decisions,
            expected_job_sha256=self.job.identity, source_approval=self.source_token(g) if source is None else source,
            classification_approval=self.review_token(g) if review is None else review,cancelled=cancelled)

    def checkpoint(self,revision,*,g=None,source=None,cancelled=NO):
        g=g or self.guardian
        return p.guarded_checkpoint(g,self.db,self.fd,self.scope,self.claim,self.preview,self.decisions,
            expected_job_sha256=self.job.identity,expected_revision=revision,
            source_approval=self.source_token(g) if source is None else source,cancelled=cancelled)

    def inspect(self):
        return p.guarded_inspect(self.guardian,self.db,self.fd,self.scope,self.claim,self.preview,self.decisions,
            expected_job_sha256=self.job.identity,cancelled=NO)

    def test_exact_resume_and_no_content_storage(self):
        self.assertEqual(self.create().completed,0)
        first=self.checkpoint(0)
        self.assertEqual((first.completed,first.total),(8,10))
        self.db.close()
        self.db=sqlite3.connect(self.path,timeout=.1)
        self.assertEqual(self.inspect(),first)
        with patch.object(reader,"guarded_preview",side_effect=AssertionError("stale read")):
            with self.assertRaises(ValueError):
                self.checkpoint(0)
        end=self.checkpoint(8)
        self.assertEqual((end.completed,end.total),(10,10))
        self.assertEqual(end.checkpoint_sha256[:8],first.checkpoint_sha256)
        self.assertEqual(self.inspect(),end)
        self.assertFalse(end.factual_verification)
        self.assertTrue(end.content_review_required)
        self.assertFalse(end.production_qualified)
        self.assertEqual(self.source.read_bytes(),DATA)
        with self.assertRaises(ValueError):
            self.checkpoint(10)
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(len(self.db.execute("SELECT * FROM knowledge_library_checkpoints").fetchall()),10)
        self.assertNotIn(b"fixture 0",self.path.read_bytes())
        self.assertTrue(self.guardian.audit(action=c.REVIEW,decision="allow"))

    def test_separate_permissions_and_approvals(self):
        with self.assertRaises(PermissionError):
            self.create(source="")
        with self.assertRaises(PermissionError):
            self.create(review="")
        for action in (p.CREATE,reader.READ,reader.PREVIEW,c.CLASSIFY):
            g=self.guard(action,allowed=ALLOWED-{action})
            with patch.object(reader,"guarded_preview",side_effect=AssertionError("unexpected read")):
                with self.assertRaises(PermissionError):
                    self.create(g=g)
        self.assertEqual(self.db.execute("SELECT count(*) FROM knowledge_library_jobs").fetchone()[0],0)
        self.create()
        g=self.guard("no-checkpoint",allowed=ALLOWED-{p.CHECKPOINT})
        with self.assertRaises(PermissionError):
            self.checkpoint(0,g=g)
        self.assertEqual(self.inspect().completed,0)

    def test_fresh_source_approval_and_source_mutation(self):
        self.create()
        token=self.source_token()
        first=self.checkpoint(0,source=token)
        with self.assertRaises(PermissionError):
            self.checkpoint(8,source=token)
        self.source.write_bytes(DATA.replace(b"fixture",b"changed"))
        with self.assertRaises(PermissionError):
            self.checkpoint(8)
        self.assertEqual(self.inspect(),first)

    def test_review_change_and_wrong_job_rejected_before_read(self):
        self.create()
        other=(replace(self.decisions[0],evidence_class=c.EvidenceClass.UNKNOWN),)+self.decisions[1:]
        self.assertNotEqual(p.plan(self.scope,self.claim,self.preview,other).identity,self.job.identity)
        with patch.object(reader,"guarded_preview",side_effect=AssertionError("wrong plan read")):
            with self.assertRaises(ValueError):
                p.guarded_checkpoint(self.guardian,self.db,self.fd,self.scope,self.claim,self.preview,other,
                    expected_job_sha256=self.job.identity,expected_revision=0,
                    source_approval=self.source_token(),cancelled=NO)
        self.assertEqual(self.inspect().completed,0)

    def test_checkpoint_integrity_rejects_malformed_chain(self):
        self.create()
        self.checkpoint(0)
        for field,value in (("checkpoint_sha256","b"*64),("record_sha256","c"*64),
                            ("evidence_class","unknown"),("ordinal",99)):
            with self.subTest(field=field):
                original=self.db.execute("SELECT "+field+" FROM knowledge_library_checkpoints WHERE ordinal=1").fetchone()[0]
                self.db.execute("UPDATE knowledge_library_checkpoints SET "+field+"=? WHERE ordinal=1",(value,))
                self.db.commit()
                with self.assertRaises(ValueError):
                    self.inspect()
                ordinal=99 if field=="ordinal" else 1
                self.db.execute("UPDATE knowledge_library_checkpoints SET "+field+"=? WHERE ordinal=?",(original,ordinal))
                self.db.commit()
        self.assertEqual(self.inspect().completed,8)
        self.db.execute("DELETE FROM knowledge_library_checkpoints WHERE ordinal=8")
        self.db.commit()
        with self.assertRaises(ValueError):
            self.inspect()

    def test_revocation_after_source_and_partial_transaction_rollback(self):
        self.create()
        actual=reader.guarded_preview
        def revoke(*args,**kwargs):
            result=actual(*args,**kwargs)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            return result
        with patch.object(reader,"guarded_preview",side_effect=revoke):
            with self.assertRaises((PermissionError,InterruptedError)):
                self.checkpoint(0)
        self.assertEqual(self.inspect().completed,0)
        def cancel_on_insert():
            return self.db.execute("SELECT count(*) FROM knowledge_library_checkpoints").fetchone()[0]>0
        with self.assertRaises(InterruptedError):
            self.checkpoint(0,cancelled=cancel_on_insert)
        self.assertEqual(self.inspect().completed,0)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.checkpoint(0).completed,8)

    def test_cancel_review_before_creation(self):
        actual=c.guarded_review
        def revoke(*args,**kwargs):
            result=actual(*args,**kwargs)
            self.guardian.set_stopped(True)
            self.guardian.set_stopped(False)
            return result
        with patch.object(c,"guarded_review",side_effect=revoke):
            with self.assertRaises((PermissionError,InterruptedError)):
                self.create()
        self.assertEqual(self.db.execute("SELECT count(*) FROM knowledge_library_jobs").fetchone()[0],0)

    def test_busy_lease_and_invalid_durability(self):
        with worker_lease(self.fd), patch.object(reader,"guarded_preview",side_effect=AssertionError("busy read")):
            with self.assertRaises(WorkerBusy):
                self.create()
        self.db.execute("PRAGMA synchronous=OFF")
        with self.assertRaises(RuntimeError):
            self.create()
        self.db.execute("PRAGMA synchronous=FULL")
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):
            self.create()
        self.path.chmod(0o600)
        self.create()

    def test_orphan_checkpoint_rejected_before_source_read(self):
        self.db.execute("INSERT INTO knowledge_library_checkpoints VALUES (?,?,?,?,?)",
            (self.job.identity,1,"a"*64,"unknown","b"*64))
        self.db.commit()
        with patch.object(reader,"guarded_preview",side_effect=AssertionError("orphan read")):
            with self.assertRaisesRegex(ValueError,"Orphan"):
                self.create()

    def test_unrelated_schema_and_schema_drift(self):
        foreign=self.private/"foreign.sqlite"
        with sqlite3.connect(foreign,timeout=.1) as db:
            foreign.chmod(0o600)
            db.execute("CREATE TABLE unrelated(x)")
            db.commit()
            with self.assertRaises(ValueError):
                p.initialize(db,self.fd)
        self.db.execute("CREATE TABLE sqliteXunexpected(x)")
        self.db.commit()
        with self.assertRaises(ValueError):
            self.create()
        self.db.execute("DROP TABLE sqliteXunexpected")
        self.db.commit()
        self.create()
        self.db.execute("PRAGMA user_version=99")
        with self.assertRaises(ValueError):
            self.inspect()


if __name__=="__main__":
    unittest.main()
