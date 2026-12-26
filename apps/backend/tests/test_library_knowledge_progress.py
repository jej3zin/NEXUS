from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import os
import json
import multiprocessing
import signal
import time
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
from nexus import library_knowledge_reference as ref
from nexus import library_knowledge_search as search
from nexus import library_knowledge_search_batch as batch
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

    def reference_guard(self):
        return self.guard("reference", ALLOWED | {ref.REFERENCE}, APPROVALS | {ref.APPROVE})

    def reference_token(self, g, purpose, ordinal):
        return g.approve(ref.APPROVE, ref.approval_scope(
            self.scope,self.claim,self.preview,self.decisions,purpose=purpose,ordinal=ordinal))

    def reference(self, g, purpose, ordinal, *, token=None, source=None, cancelled=NO):
        return ref.guarded_reference(g,self.db,self.fd,self.scope,self.claim,
            self.preview,self.decisions,expected_job_sha256=self.job.identity,
            purpose=purpose,ordinal=ordinal,approval=token if token is not None else
            self.reference_token(g,purpose,ordinal),
            source_approval=self.source_token(g) if source is None else source,
            cancelled=cancelled)

    def completed(self):
        self.create()
        self.checkpoint(0)
        return self.checkpoint(8)

    def test_reference_exact_class_and_no_canonical_writes(self):
        self.source.write_bytes(b'{"text":"same occurrence"}\n'*10)
        self.claim,self.preview,self.decisions,self.job=self.inputs()
        end=self.completed()
        g=self.reference_guard()
        # Identical content at distinct ordinals has distinct classification.
        for ordinal,purpose in enumerate(
                (c.ReferencePurpose.FACT_CLAIMS,c.ReferencePurpose.HYPOTHESES,
                 c.ReferencePurpose.OPINIONS,c.ReferencePurpose.FICTION,
                 c.ReferencePurpose.UNKNOWN),1):
            with self.subTest(ordinal=ordinal):
                result=self.reference(g,purpose,ordinal)
                self.assertEqual(result.ordinal,ordinal)
                self.assertEqual(result.record_sha256,self.preview.record_sha256[ordinal-1])
                self.assertEqual(result.checkpoint_sha256,end.checkpoint_sha256[ordinal-1])
                self.assertEqual(result.content,'{"text":"same occurrence"}')
                self.assertEqual(result.evidence_class,self.decisions[ordinal-1].evidence_class)
                self.assertFalse(result.factual_verification)
                self.assertTrue(result.review_required)
                self.assertNotIn("same occurrence",repr(result))
        self.assertNotIn(b"same occurrence",self.path.read_bytes())
        self.assertEqual(self.inspect(),end)
        self.assertTrue(g.audit(action=ref.APPROVE,decision="allow"))

    def test_reference_incomplete_wrong_class_verified_denied_before_io(self):
        self.create()
        g=self.reference_guard()
        with patch.object(reader,"_observe",side_effect=AssertionError("unexpected source read")):
            with self.assertRaises(PermissionError):
                self.reference(g,c.ReferencePurpose.FACT_CLAIMS,1)
        self.checkpoint(0)
        self.checkpoint(8)
        with patch.object(reader,"_observe",side_effect=AssertionError("unexpected source read")):
            for purpose in (c.ReferencePurpose.VERIFIED_FACTS,c.ReferencePurpose.FICTION):
                with self.subTest(purpose=purpose), self.assertRaises(PermissionError):
                    self.reference(g,purpose,1,token="invalid")
            with self.assertRaises(ValueError):
                self.reference(g,c.ReferencePurpose.FACT_CLAIMS,True,token="invalid")

    def test_reference_independent_exact_one_use_approvals(self):
        self.completed()
        g=self.reference_guard()
        purpose=c.ReferencePurpose.FACT_CLAIMS
        token=self.reference_token(g,purpose,1)
        source=self.source_token(g)
        with patch.object(reader,"_observe",side_effect=AssertionError("unexpected source read")):
            with self.assertRaises(PermissionError):
                self.reference(g,purpose,6,token=token)
        # Guardian burns a mismatched grant; request a new exact grant.
        token=self.reference_token(g,purpose,1)
        self.reference(g,purpose,1,token=token,source=source)
        with self.assertRaises(PermissionError):
            self.reference(g,purpose,1,token=token)
        with self.assertRaises(PermissionError):
            self.reference(g,purpose,1,source=source)
        for action in (ref.REFERENCE,p.INSPECT,reader.READ,reader.PREVIEW):
            denied=self.guard("deny-"+action,(ALLOWED | {ref.REFERENCE})-{action},
                              APPROVALS | {ref.APPROVE})
            with patch.object(reader,"_observe",side_effect=AssertionError("unexpected source read")):
                with self.assertRaises(PermissionError):
                    self.reference(denied,purpose,1)
        always=self.guard("always-reference",ALLOWED | {ref.REFERENCE,ref.APPROVE},APPROVALS)
        with self.assertRaises(PermissionError):
            self.reference(always,purpose,1,token="invalid")

    def test_reference_tampering_revocation_and_changed_source(self):
        self.completed()
        g=self.reference_guard()
        purpose=c.ReferencePurpose.FACT_CLAIMS
        actual=reader._observe
        def revoke(*args,**kwargs):
            result=actual(*args,**kwargs)
            g.set_stopped(True)
            g.set_stopped(False)
            return result
        with patch.object(reader,"_observe",side_effect=revoke):
            with self.assertRaises((PermissionError,InterruptedError)):
                self.reference(g,purpose,1)
        self.db.execute("UPDATE knowledge_library_checkpoints SET checkpoint_sha256=? WHERE ordinal=1",("e"*64,))
        self.db.commit()
        with patch.object(reader,"_observe",side_effect=AssertionError("corrupt chain read")):
            with self.assertRaises(ValueError):
                self.reference(g,purpose,1)
        self.db.execute("UPDATE knowledge_library_checkpoints SET checkpoint_sha256=? WHERE ordinal=1",
                        (p._checkpoint_digest(self.job,self.job.identity,self.decisions[0]),))
        self.db.commit()
        self.source.write_bytes(DATA.replace(b"fixture",b"changed"))
        with self.assertRaises(PermissionError):
            self.reference(g,purpose,1)

    def search_guard(self, name="search", extra=()):
        return self.guard(name,ALLOWED | {search.SEARCH} | set(extra),
                          APPROVALS | {search.APPROVE,ref.APPROVE})

    def search_token(self,g,purpose,query,limit):
        return g.approve(search.APPROVE,search.approval_scope(
            self.scope,self.claim,self.preview,self.decisions,
            purpose=purpose,query=query,limit=limit))

    def search(self,g,*,purpose=c.ReferencePurpose.FACT_CLAIMS,query="fixture",
               limit=10,token=None,source=None,cancelled=NO):
        return search.guarded_search(g,self.db,self.fd,self.scope,self.claim,
            self.preview,self.decisions,expected_job_sha256=self.job.identity,
            purpose=purpose,query=query,limit=limit,approval=token if token is not None else
            self.search_token(g,purpose,query,limit),
            source_approval=self.source_token(g) if source is None else source,
            cancelled=cancelled)

    def test_search_rank_exact_class_occurrence_and_reference_handoff(self):
        lines=["café trem","café café café café café café","Café trem trem",
               "café trem trem trem café café","other","cafe",
               "Café trem trem","café trem","trem","cafézinho"]
        data="".join(json.dumps({"text":item},ensure_ascii=False)+"\n" for item in lines).encode()
        self.source.write_bytes(data)
        self.claim,self.preview,self.decisions,_=self.inputs()
        self.decisions=tuple(replace(d,evidence_class=(c.EvidenceClass.FICTION if d.ordinal==4
            else c.EvidenceClass.OPINION if d.ordinal==8 else c.EvidenceClass.FACT_CLAIM))
            for d in self.decisions)
        self.job=p.plan(self.scope,self.claim,self.preview,self.decisions)
        end=self.completed()
        g=self.search_guard(extra={ref.REFERENCE})
        query="ＣＡＦÉ TREM"
        result=self.search(g,query=query,limit=3)
        self.assertEqual([h.ordinal for h in result.hits],[3,7,1])
        self.assertEqual(result.total_matches,5)
        self.assertEqual(result.eligible_occurrences,8)
        self.assertEqual(result.hits[0].score,result.hits[1].score)
        self.assertEqual(result.hits[0].record_sha256,result.hits[1].record_sha256)
        self.assertNotEqual(result.hits[0].checkpoint_sha256,result.hits[1].checkpoint_sha256)
        self.assertEqual(result.terminal_checkpoint_sha256,end.checkpoint_sha256[-1])
        self.assertFalse(result.factual_verification)
        self.assertFalse(result.production_qualified)
        self.assertTrue(result.review_required)
        self.assertNotIn(query,repr(result))
        self.assertNotIn("Café trem trem",repr(result))
        self.assertNotIn("Café trem trem".encode(),self.path.read_bytes())
        self.assertNotIn(query.encode(),g.path.read_bytes())
        self.assertEqual(self.inspect(),end)
        self.assertEqual(self.source.read_bytes(),data)
        fiction=self.search(g,purpose=c.ReferencePurpose.FICTION,query=query)
        self.assertEqual([h.ordinal for h in fiction.hits],[4])
        hit=result.hits[0]
        with self.assertRaises(PermissionError):
            self.reference(g,result.purpose,hit.ordinal,token="invalid")
        opened=self.reference(g,result.purpose,hit.ordinal)
        self.assertEqual(opened.record_sha256,hit.record_sha256)
        self.assertEqual(opened.checkpoint_sha256,hit.checkpoint_sha256)
        self.assertEqual(opened.content,'{"text":"Café trem trem"}')
        self.assertTrue(g.audit(action=search.APPROVE,decision="allow"))

    def test_search_empty_and_invalid_bounds(self):
        self.completed()
        g=self.search_guard()
        result=self.search(g,query="unmatched")
        self.assertEqual((result.total_matches,result.hits),(0,()))
        self.assertEqual(result.eligible_occurrences,2)
        with patch.object(reader,"_observe",side_effect=AssertionError("invalid search read")):
            for query in ("","!","x"*257,"x"*65,"a\x00b","a\nb","a\u200db",
                          " ".join(f"t{i}" for i in range(13)),None):
                with self.subTest(query=repr(query)),self.assertRaises(ValueError):
                    self.search(g,query=query,token="invalid")
            for limit in (True,0,11,1.5):
                with self.subTest(limit=limit),self.assertRaises(ValueError):
                    self.search(g,limit=limit,token="invalid")
            with self.assertRaises(PermissionError):
                self.search(g,purpose=c.ReferencePurpose.VERIFIED_FACTS,token="invalid")
            with self.assertRaises(ValueError):
                self.search(g,purpose="fact_claims",token="invalid")

    def test_search_independent_exact_query_and_one_use_grants(self):
        self.completed()
        g=self.search_guard(extra={ref.REFERENCE})
        purpose=c.ReferencePurpose.FACT_CLAIMS
        source=self.source_token(g)
        for changes in (dict(query="Fixture"),dict(limit=1),dict(purpose=c.ReferencePurpose.FICTION)):
            token=self.search_token(g,purpose,"fixture",10)
            with patch.object(reader,"_observe",side_effect=AssertionError("mismatched grant read")):
                with self.assertRaises(PermissionError):
                    self.search(g,token=token,source=source,**changes)
        token=self.search_token(g,purpose,"fixture",10)
        self.assertEqual(self.search(g,token=token,source=source).total_matches,2)
        with self.assertRaises(PermissionError):
            self.search(g,token=token)
        with self.assertRaises(PermissionError):
            self.search(g,source=source)
        with self.assertRaises(PermissionError):
            self.reference(g,purpose,1,token=self.search_token(g,purpose,"fixture",10))
        with self.assertRaises(PermissionError):
            self.search(g,token=self.reference_token(g,purpose,1))

    def test_search_permissions_incomplete_busy_and_corrupt_chain(self):
        self.create()
        g=self.search_guard()
        with patch.object(reader,"_observe",side_effect=AssertionError("unavailable search read")):
            with self.assertRaises(PermissionError):
                self.search(g)
        self.checkpoint(0)
        self.checkpoint(8)
        with patch.object(reader,"_observe",side_effect=AssertionError("unauthorized search read")):
            for action in (search.SEARCH,p.INSPECT,reader.READ,reader.PREVIEW):
                denied=self.guard("search-deny-"+action,(ALLOWED|{search.SEARCH})-{action},
                                  APPROVALS|{search.APPROVE})
                with self.subTest(action=action),self.assertRaises(PermissionError):
                    self.search(denied)
            always=self.guard("always-search",ALLOWED|{search.SEARCH,search.APPROVE},APPROVALS)
            with self.assertRaises(PermissionError):
                self.search(always,token="invalid")
            with worker_lease(self.fd):
                with self.assertRaises(WorkerBusy):
                    self.search(g)
            self.db.execute("UPDATE knowledge_library_checkpoints SET checkpoint_sha256=? WHERE ordinal=1",("e"*64,))
            self.db.commit()
            with self.assertRaises(ValueError):
                self.search(g)

    def test_search_deadline_revocation_and_source_mutation(self):
        end=self.completed()
        g=self.search_guard()
        with patch.object(search,"monotonic",side_effect=(0,6)):
            with self.assertRaises(TimeoutError):
                self.search(g)
        actual=search._rank
        def revoke(*args,**kwargs):
            value=actual(*args,**kwargs)
            g.set_stopped(True)
            g.set_stopped(False)
            return value
        with patch.object(search,"_rank",side_effect=revoke):
            with self.assertRaises((PermissionError,InterruptedError)):
                self.search(g)
        self.assertEqual(self.inspect(),end)
        self.source.write_bytes(DATA.replace(b"fixture",b"changed"))
        with self.assertRaises(PermissionError):
            self.search(g)
        self.assertEqual(self.inspect(),end)

    def test_search_revalidates_all_canonical_record_bytes(self):
        self.completed()
        g=self.search_guard()
        actual=ref.knowledge_stage.manifest
        def corrupt(*args,**kwargs):
            meta,records=actual(*args,**kwargs)
            # Even the unselected class must match the canonical record digest.
            return meta,(records[0],replace(records[1],content="corrupt"))+records[2:]
        with patch.object(ref.knowledge_stage,"manifest",side_effect=corrupt):
            with self.assertRaisesRegex(ValueError,"occurrence changed"):
                self.search(g)
        self.assertEqual(self.search(g).total_matches,2)

    def batch_source(self,name,*,complete=True):
        lines=("café trem","café","café trem trem trem","other")
        data="".join(json.dumps({"text":line},ensure_ascii=False)+"\n" for line in lines).encode()
        path=self.source.parent/(name+".jsonl")
        path.write_bytes(data)
        st=path.stat()
        entry=InventoryEntry(ROOT+b"/"+path.name.encode(),st.st_size,st.st_mtime_ns,
                             st.st_ino,st.st_ctime_ns)
        claim=SourceClaim(self.scope.uuid,ROOT,entry,"jsonl",sha256(data).hexdigest(),"a"*64)
        candidate=preview(claim,data,cancelled=NO)
        decisions=tuple(c.ClassDecision(i,h,c.EvidenceClass.FICTION if i==3 else
                        c.EvidenceClass.FACT_CLAIM) for i,h in enumerate(candidate.record_sha256,1))
        job=p.plan(self.scope,claim,candidate,decisions)
        g=self.guardian
        def source_token():
            return g.approve(reader.ELIGIBILITY,self.scope.approval_scope(claim))
        p.guarded_create(g,self.db,self.fd,self.scope,claim,candidate,decisions,
            expected_job_sha256=job.identity,source_approval=source_token(),
            classification_approval=g.approve(c.REVIEW,c.approval_scope(candidate,decisions)),
            cancelled=NO)
        if complete:
            p.guarded_checkpoint(g,self.db,self.fd,self.scope,claim,candidate,decisions,
                expected_job_sha256=job.identity,expected_revision=0,
                source_approval=source_token(),cancelled=NO)
        return batch.Source(self.scope,claim,candidate,decisions,job.identity)

    def batch_guard(self,name="batch",extra=()):
        return self.guard(name,ALLOWED|{search.SEARCH,batch.SEARCH}|set(extra),
                          APPROVALS|{search.APPROVE,batch.APPROVE,ref.APPROVE})

    def batch_grants(self,g,sources,query,limit,purpose):
        return tuple(batch.Grant(s.expected_job_sha256,
            g.approve(search.APPROVE,search.approval_scope(s.scope,s.claim,s.candidate,s.decisions,
                        purpose=purpose,query=query,limit=limit)),
            g.approve(reader.ELIGIBILITY,s.scope.approval_scope(s.claim))) for s in sources)

    def batch_token(self,g,sources,query,limit,purpose):
        return g.approve(batch.APPROVE,batch.approval_scope(
            sources,purpose=purpose,query=query,limit=limit))

    def batch_search(self,g,sources,*,query="café trem",limit=10,
                     purpose=c.ReferencePurpose.FACT_CLAIMS,grants=None,token=None,cancelled=NO):
        return batch.guarded_search(g,self.db,self.fd,sources,purpose=purpose,query=query,limit=limit,
            grants=self.batch_grants(g,sources,query,limit,purpose) if grants is None else grants,
            approval=self.batch_token(g,sources,query,limit,purpose) if token is None else token,
            cancelled=cancelled)

    def test_batch_rank_across_sources_preserves_identical_occurrences(self):
        sources=(self.batch_source("first"),self.batch_source("second"))
        g=self.batch_guard(extra={ref.REFERENCE})
        purpose=c.ReferencePurpose.FACT_CLAIMS
        query="café trem"
        ids=sorted(s.expected_job_sha256 for s in sources)
        self.assertEqual(batch.approval_scope(sources,purpose=purpose,query=query,limit=3),
                         batch.approval_scope(sources[::-1],purpose=purpose,query=query,limit=3))
        before=self.path.read_bytes()
        first=self.batch_search(g,sources,limit=3)
        second=self.batch_search(g,sources[::-1],limit=3)
        self.assertEqual(first,second)
        self.assertEqual([s.job_sha256 for s in first.sources],ids)
        self.assertEqual([(r.job_sha256,r.hit.ordinal) for r in first.hits],
                         [(ids[0],1),(ids[1],1),(ids[0],2)])
        self.assertEqual(first.total_matches,4)
        self.assertEqual(first.eligible_occurrences,6)
        self.assertEqual(first.hits[0].hit.record_sha256,first.hits[1].hit.record_sha256)
        self.assertNotEqual(first.hits[0].hit.checkpoint_sha256,first.hits[1].hit.checkpoint_sha256)
        self.assertFalse(first.factual_verification)
        self.assertTrue(first.review_required)
        self.assertFalse(first.production_qualified)
        self.assertNotIn(query,repr(first))
        self.assertEqual(self.path.read_bytes(),before)
        self.assertNotIn(query.encode(),g.path.read_bytes())
        # A hit must be opened against its original exact source with new R4b grants.
        hit=first.hits[0]
        source=next(s for s in sources if s.expected_job_sha256==hit.job_sha256)
        args=(g,self.db,self.fd,source.scope,source.claim,source.candidate,source.decisions)
        kw=dict(expected_job_sha256=hit.job_sha256,purpose=purpose,ordinal=hit.hit.ordinal,
                cancelled=NO)
        with self.assertRaises(PermissionError):
            ref.guarded_reference(*args,**kw,approval="invalid",source_approval="invalid")
        opened=ref.guarded_reference(*args,**kw,
            approval=g.approve(ref.APPROVE,ref.approval_scope(source.scope,source.claim,
                source.candidate,source.decisions,purpose=purpose,ordinal=hit.hit.ordinal)),
            source_approval=g.approve(reader.ELIGIBILITY,source.scope.approval_scope(source.claim)))
        self.assertEqual(opened.record_sha256,hit.hit.record_sha256)
        self.assertEqual(opened.checkpoint_sha256,hit.hit.checkpoint_sha256)
        self.assertTrue(g.audit(action=batch.APPROVE,decision="allow"))
        fiction=self.batch_search(g,sources,purpose=c.ReferencePurpose.FICTION)
        self.assertEqual([r.hit.ordinal for r in fiction.hits],[3,3])
        empty=self.batch_search(g,sources,query="notfound")
        self.assertEqual((empty.total_matches,empty.hits,len(empty.sources)),(0,(),2))

    def test_batch_rejects_duplicate_changed_or_oversized_selection(self):
        a=self.batch_source("first")
        b=self.batch_source("second")
        g=self.batch_guard()
        altered=replace(a,decisions=(replace(a.decisions[0],evidence_class=c.EvidenceClass.UNKNOWN),)+a.decisions[1:])
        altered=replace(altered,expected_job_sha256=p.plan(
            altered.scope,altered.claim,altered.candidate,altered.decisions).identity)
        purpose=c.ReferencePurpose.FACT_CLAIMS
        with patch.object(reader,"_observe",side_effect=AssertionError("invalid selection read")):
            for sources in ((),(a,a),(a,altered),(a,b)*3,[a,b],(replace(a,expected_job_sha256="b"*64),b)):
                with self.subTest(sources=type(sources)),self.assertRaises(ValueError):
                    self.batch_search(g,sources,grants=(),token="invalid")
            with self.assertRaises(PermissionError):
                self.batch_search(g,(a,b),purpose=c.ReferencePurpose.VERIFIED_FACTS,grants=(),token="invalid")
            with patch.object(batch,"MAX_SOURCE_BYTES",1):
                with self.assertRaises(ValueError):
                    self.batch_search(g,(a,b),grants=(),token="invalid")
        token=self.batch_token(g,(a,b),"café trem",10,purpose)
        third=self.batch_source("third")
        with patch.object(reader,"_observe",side_effect=AssertionError("changed selection read")):
            with self.assertRaises(PermissionError):
                self.batch_search(g,(a,third),token=token)

    def test_batch_four_sources_global_limit_and_source_grant_binding(self):
        sources=tuple(self.batch_source("source-"+str(i)) for i in range(4))
        g=self.batch_guard()
        result=self.batch_search(g,sources,limit=5)
        self.assertEqual((len(result.sources),len(result.hits),result.total_matches),(4,5,8))
        fifth=self.batch_source("fifth")
        with self.assertRaises(ValueError):
            self.batch_search(g,sources+(fifth,),grants=(),token="invalid")
        grants=self.batch_grants(g,sources,"café trem",10,c.ReferencePurpose.FACT_CLAIMS)
        swapped=(replace(grants[0],source_approval=grants[1].source_approval),
                 replace(grants[1],source_approval=grants[0].source_approval))+grants[2:]
        with self.assertRaises(PermissionError):
            self.batch_search(g,sources,grants=swapped)

    def test_batch_exact_grant_pairs_and_one_use(self):
        sources=(self.batch_source("first"),self.batch_source("second"))
        g=self.batch_guard()
        purpose=c.ReferencePurpose.FACT_CLAIMS
        query="café trem"
        grants=self.batch_grants(g,sources,query,10,purpose)
        with patch.object(reader,"_observe",side_effect=AssertionError("bad grant read")):
            for bad in ((),grants[:1],(grants[0],grants[0]),
                        (grants[0],replace(grants[1],job_sha256="b"*64)),
                        (grants[0],replace(grants[1],source_approval=grants[0].source_approval))):
                with self.assertRaises(PermissionError):
                    self.batch_search(g,sources,grants=bad,token="invalid")
            token=self.batch_token(g,sources,query,10,purpose)
            with self.assertRaises(PermissionError):
                self.batch_search(g,sources,query=query.upper(),grants=grants,token=token)
            swapped=(replace(grants[0],search_approval=grants[1].search_approval),
                     replace(grants[1],search_approval=grants[0].search_approval))
            with self.assertRaises(PermissionError):
                self.batch_search(g,sources,grants=swapped)
        grants=self.batch_grants(g,sources,query,10,purpose)
        token=self.batch_token(g,sources,query,10,purpose)
        self.assertEqual(self.batch_search(g,sources,grants=grants[::-1],token=token).total_matches,4)
        with patch.object(reader,"_observe",side_effect=AssertionError("replayed grant read")):
            with self.assertRaises(PermissionError):
                self.batch_search(g,sources,token=token)
            with self.assertRaises(PermissionError):
                self.batch_search(g,sources,grants=grants)

    def test_batch_all_complete_before_reads_and_permissions(self):
        a=self.batch_source("first")
        b=self.batch_source("second",complete=False)
        g=self.batch_guard()
        with patch.object(reader,"_observe",side_effect=AssertionError("incomplete selection read")):
            with self.assertRaises(PermissionError):
                self.batch_search(g,(a,b))
        good=(a,self.batch_source("third"))
        with patch.object(reader,"_observe",side_effect=AssertionError("denied batch read")):
            for action in batch._ACTIONS:
                denied=self.guard("batch-deny-"+action,(ALLOWED|{search.SEARCH,batch.SEARCH})-{action},
                    APPROVALS|{search.APPROVE,batch.APPROVE})
                with self.subTest(action=action),self.assertRaises(PermissionError):
                    self.batch_search(denied,good)
            always=self.guard("always-batch",ALLOWED|{search.SEARCH,batch.SEARCH,batch.APPROVE},
                              APPROVALS|{search.APPROVE})
            with self.assertRaises(PermissionError):
                self.batch_search(always,good,token="invalid")
            with worker_lease(self.fd):
                with self.assertRaises(WorkerBusy):
                    self.batch_search(g,good)
            self.db.execute("UPDATE knowledge_library_checkpoints SET checkpoint_sha256=? WHERE identity=? AND ordinal=1",
                            ("e"*64,good[1].expected_job_sha256))
            self.db.commit()
            with self.assertRaises(ValueError):
                self.batch_search(g,good)

    def test_batch_late_source_failure_no_partial_return(self):
        sources=tuple(sorted((self.batch_source("first"),self.batch_source("second")),
                             key=lambda s:s.expected_job_sha256))
        g=self.batch_guard()
        path=self.volume/sources[1].claim.entry.path.decode()
        path.write_bytes(path.read_bytes().replace(b"trem",b"xxxx"))
        before=self.path.read_bytes()
        actual=ref._canonical_records
        seen=[]
        def record(*args,**kwargs):
            result=actual(*args,**kwargs)
            seen.append(result[0].identity)
            return result
        with patch.object(ref,"_canonical_records",side_effect=record):
            with self.assertRaises(PermissionError):
                self.batch_search(g,sources)
        self.assertEqual(seen,[sources[0].candidate.identity])
        self.assertEqual(before,self.path.read_bytes())
        with worker_lease(self.fd):
            pass

    def test_batch_cancel_revoke_deadline_and_final_chain_recheck(self):
        sources=(self.batch_source("first"),self.batch_source("second"))
        g=self.batch_guard()
        actual=search._rank
        count=[]
        def revoke(*args,**kwargs):
            value=actual(*args,**kwargs)
            count.append(1)
            g.set_stopped(True)
            g.set_stopped(False)
            return value
        with patch.object(search,"_rank",side_effect=revoke):
            with self.assertRaises((PermissionError,InterruptedError)):
                self.batch_search(g,sources)
        self.assertEqual(count,[1])
        clock=[0]
        def expire(*args,**kwargs):
            value=actual(*args,**kwargs)
            clock[0]=61
            return value
        with patch.object(batch,"monotonic",side_effect=lambda:clock[0]),patch.object(search,"_rank",side_effect=expire):
            with self.assertRaises(InterruptedError):
                self.batch_search(g,sources)
        with self.assertRaises(InterruptedError):
            self.batch_search(g,sources,cancelled=lambda:True)
        calls=[]
        def alter(*args,**kwargs):
            result=actual(*args,**kwargs)
            calls.append(1)
            if len(calls)==2:
                self.db.execute("UPDATE knowledge_library_checkpoints SET checkpoint_sha256=? WHERE identity=? AND ordinal=1",
                                ("c"*64,sources[0].expected_job_sha256))
                self.db.commit()
            return result
        with patch.object(search,"_rank",side_effect=alter):
            with self.assertRaises(ValueError):
                self.batch_search(g,sources)
        self.assertEqual(calls,[1,1])
        with worker_lease(self.fd):
            pass

    @unittest.skipUnless("fork" in multiprocessing.get_all_start_methods(),"Linux fork crash fixture")
    def test_sigkill_checkpoint_rollback_and_committed_resume(self):
        self.create()
        first=self.checkpoint(0)
        path=self.guardian.path
        ctx=multiprocessing.get_context("fork")

        def crash(committed):
            # No inherited SQLite connection. Child owns fresh connections and
            # uses an independently issued approval for the real checkpoint.
            self.db.close()
            recv,send=ctx.Pipe(duplex=False)
            def worker():
                recv.close()
                self.db=sqlite3.connect(self.path,timeout=.1)
                self.guardian=RuntimeGuardian(path,Policy(ALLOWED,APPROVALS))
                def cut():
                    count=self.db.execute("SELECT count(*) FROM knowledge_library_checkpoints").fetchone()[0]
                    if not committed and count==9:
                        send.send("mid-transaction")
                        time.sleep(30)
                        raise RuntimeError("parent did not terminate fixture")
                    return False
                result=self.checkpoint(8,cancelled=cut)
                if committed and result.completed==10:
                    send.send("after-commit")
                    time.sleep(30)
            process=ctx.Process(target=worker)
            process.start()
            send.close()
            try:
                self.assertTrue(recv.poll(10),"Child did not reach crash point")
                self.assertEqual(recv.recv(),"after-commit" if committed else "mid-transaction")
                if not committed:
                    with self.assertRaises(WorkerBusy):
                        with worker_lease(self.fd):
                            pass
                process.kill()
                process.join(5)
                self.assertEqual(process.exitcode,-signal.SIGKILL)
            finally:
                if process.is_alive():
                    process.kill()
                    process.join(5)
                process.close()
                recv.close()
                self.db=sqlite3.connect(self.path,timeout=.1)
                self.guardian=RuntimeGuardian(path,Policy(ALLOWED,APPROVALS))
            self.assertEqual(self.db.execute("PRAGMA quick_check").fetchall(),[("ok",)])
            with worker_lease(self.fd):
                pass

        crash(False)
        self.assertEqual(self.inspect(),first)
        self.assertEqual(self.db.execute("SELECT count(*) FROM knowledge_library_checkpoints").fetchone()[0],8)
        crash(True)
        end=self.inspect()
        self.assertEqual((end.completed,end.total),(10,10))
        self.assertEqual(end.checkpoint_sha256[:8],first.checkpoint_sha256)
        self.assertEqual(self.source.read_bytes(),DATA)
        self.assertFalse(end.production_qualified)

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
