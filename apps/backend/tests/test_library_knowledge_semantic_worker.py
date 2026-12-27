import unittest
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from unittest.mock import patch

import test_library_knowledge_progress as fixtures
from nexus import library_knowledge_classification as c
from nexus import library_knowledge_reader as reader
from nexus import library_knowledge_reference as reference
from nexus import library_knowledge_semantic_plan as s
from nexus import library_knowledge_semantic_rank as r
from nexus import library_knowledge_semantic_worker as w
from nexus.library_quarantine_worker import worker_lease, WorkerBusy
from nexus.guardian import Policy


class SemanticWorkerTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.ProgressTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.sources = (self.f.batch_source("first"), self.f.batch_source("second"))
        self.g = self.f.guard("semantic", frozenset(w.ACTIONS)|{"guardian.stop","guardian.resume"},
                              frozenset(w.APPROVALS))
        self.events = []
        self.attempts = []
        self.intent = dict(purpose=c.ReferencePurpose.FACT_CLAIMS, query="café trem", limit=4,
                           profile=s.EmbeddingProfile("ollama","nomic-embed-text:latest","b"*64,2048,3))
        self.hook = lambda a, i, stop: None
        self.response = lambda a, ev: w.Response(a.identity, ev)
        self.cleanup_error = False

    def opts(self, sources, **changes):
        opts = self.intent | changes
        return opts | {"expected_plan_sha256":s.plan(sources, **opts).identity}

    def grants(self, sources, g, opts, timeout):
        scopes = w.approval_scopes(sources, timeout_seconds=timeout, **opts)
        return dict(grants=tuple(w.Grant(x.expected_job_sha256,
                    g.approve(reader.ELIGIBILITY,x.scope.approval_scope(x.claim))) for x in sources),
                    selection_approval=g.approve(w.SELECT_APPROVE,scopes[w.SELECT_APPROVE]),
                    inference_approval=g.approve(w.INFER_APPROVE,scopes[w.INFER_APPROVE]),
                    publication_approval=g.approve(w.PUBLISH_APPROVE,scopes[w.PUBLISH_APPROVE]))

    @contextmanager
    def admit(self, attempt, stop, deadline):
        self.events.append("admit")
        self.attempts.append(attempt.identity)
        try:
            yield self.runner
        finally:
            self.events.append("cleanup")
            if self.cleanup_error:
                raise RuntimeError("fixture cleanup failed")

    def runner(self, attempt, inputs, stop, deadline):
        self.events.append("run")
        self.assertFalse(stop())
        self.assertEqual(tuple(x.request.identity for x in inputs),attempt.request_sha256)
        self.assertEqual(inputs[0].content,"café trem")
        self.assertEqual(len(inputs),7)
        for item in inputs:
            self.assertEqual(sha256(item.content.encode()).hexdigest(),item.request.input_sha256)
            self.assertNotIn("trem trem trem",item.content)
        self.hook(attempt,inputs,stop)
        return self.response(attempt,tuple(r.capture(x.request,(1,0,0)) for x in inputs))

    def run_fixture(self, sources=None, g=None, grants=None, timeout=60, admission=None, cancelled=lambda:False,
                    **changes):
        sources=self.sources if sources is None else sources
        g=self.g if g is None else g
        opts=self.opts(sources, **changes)
        kwargs=self.grants(sources,g,opts,timeout) if grants is None else grants
        return w.guarded_execute_fixture(g,self.f.db,self.f.fd,sources,**opts,**kwargs,
            timeout_seconds=timeout,admit_fixture=self.admit if admission is None else admission,cancelled=cancelled)

    def test_exact_authorized_attempt_and_cleanup_before_publish(self):
        original=self.f.path.read_bytes()
        opts=self.opts(self.sources)
        grants=self.grants(self.sources,self.g,opts,60)
        first=self.run_fixture(grants=grants)
        self.assertEqual(self.events,["admit","run","cleanup"])
        second=self.run_fixture(sources=self.sources[::-1])
        self.assertNotEqual(first.attempt_sha256,second.attempt_sha256)
        self.assertEqual(first.ranking,second.ranking)
        self.assertEqual(first.ranking.eligible_occurrences,6)
        self.assertEqual(len(first.ranking.hits),4)
        self.assertTrue(first.fixture_only)
        self.assertFalse(first.production_qualified)
        self.assertFalse(first.ranking.inference_verified)
        self.assertEqual(self.f.path.read_bytes(),original)
        for action in (w.SELECT_APPROVE,w.INFER_APPROVE,w.PUBLISH_APPROVE,reader.ELIGIBILITY):
            self.assertTrue(self.g.audit(action=action,decision="allow"))
        with patch.object(reader,"_observe",side_effect=AssertionError("replayed approval read")):
            with self.assertRaises(PermissionError): self.run_fixture(grants=grants)
        with worker_lease(self.f.fd): pass

    def test_independent_exact_approvals_before_admission(self):
        with patch.object(reader,"_observe",side_effect=AssertionError("invalid approval read")):
            for name in ("selection_approval","inference_approval","publication_approval"):
                opts=self.opts(self.sources)
                grants=self.grants(self.sources,self.g,opts,60)
                grants[name]="invalid"
                with self.subTest(name=name),self.assertRaises(PermissionError): self.run_fixture(grants=grants)
            grants=self.grants(self.sources,self.g,self.opts(self.sources),60)
            grants["publication_approval"]=grants["inference_approval"]
            with self.assertRaises(PermissionError): self.run_fixture(grants=grants)
            grants=self.grants(self.sources,self.g,self.opts(self.sources),60)
            with self.assertRaises(PermissionError): self.run_fixture(grants=grants,timeout=59)
            grants=self.grants(self.sources,self.g,self.opts(self.sources),60)
            with self.assertRaises(PermissionError): self.run_fixture(grants=grants,limit=3)
        self.assertEqual(self.events,[])

    def test_permissions_busy_and_incomplete_before_payload(self):
        with patch.object(reader,"_observe",side_effect=AssertionError("denied read")):
            for action in w.ACTIONS:
                g=self.f.guard("denied-"+action,frozenset(w.ACTIONS)-{action},frozenset(w.APPROVALS))
                with self.subTest(action=action),self.assertRaises(PermissionError): self.run_fixture(g=g)
            with worker_lease(self.f.fd):
                with self.assertRaises(WorkerBusy): self.run_fixture()
        incomplete=self.f.batch_source("incomplete",complete=False)
        with patch.object(reader,"_observe",side_effect=AssertionError("incomplete read")):
            with self.assertRaises(PermissionError): self.run_fixture(sources=(self.sources[0],incomplete))
        self.assertEqual(self.events,[])

    def test_admission_denied_and_late_source_failure_no_runner(self):
        @contextmanager
        def deny(*args):
            raise RuntimeError("busy fixture model")
            yield
        with patch.object(reader,"_observe",side_effect=AssertionError("busy model read")):
            with self.assertRaises(RuntimeError): self.run_fixture(admission=deny)
        sources=tuple(sorted(self.sources,key=lambda x:x.expected_job_sha256))
        path=self.f.volume/sources[-1].claim.entry.path.decode()
        path.write_bytes(path.read_bytes()+b"\n")
        with self.assertRaises(PermissionError): self.run_fixture(sources=sources)
        self.assertEqual(self.events,["admit","cleanup"])
        with worker_lease(self.f.fd): pass

    def test_source_grants_and_input_budget(self):
        grants=self.grants(self.sources,self.g,self.opts(self.sources),60)
        a,b=grants["grants"]
        grants["grants"]=(replace(a,source_approval=b.source_approval),b)
        with self.assertRaises(PermissionError): self.run_fixture(grants=grants)
        self.assertEqual(self.events,[])
        with patch.object(w,"MAX_INPUT_BYTES",5):
            with self.assertRaises(ValueError): self.run_fixture()
        self.assertEqual(self.events,["admit","cleanup"])
        self.events.clear()
        with patch.object(w,"MAX_TOTAL_BYTES",20):
            with self.assertRaises(ValueError): self.run_fixture()
        self.assertEqual(self.events,["admit","cleanup"])

    def test_stop_resume_cancel_and_policy_change(self):
        def revoke(a,i,stop):
            self.g.set_stopped(True)
            self.g.set_stopped(False)
            self.assertTrue(stop())
        self.hook=revoke
        with self.assertRaises(InterruptedError): self.run_fixture()
        self.assertEqual(self.events,["admit","run","cleanup"])
        self.events.clear()
        with self.assertRaises(InterruptedError): self.run_fixture(cancelled=lambda:True)
        self.assertEqual(self.events,[])
        old=self.g.policy
        def change(a,i,stop):
            self.g.policy=Policy(old.allowed-{w.PUBLISH},old.approval_required)
            self.assertTrue(stop())
        self.hook=change
        try:
            with self.assertRaises(PermissionError): self.run_fixture()
        finally:
            self.g.policy=old
        self.assertEqual(self.events,["admit","run","cleanup"])

    def test_attempt_response_and_cleanup_failure(self):
        self.response=lambda a,ev:w.Response("f"*64,ev)
        with self.assertRaises(ValueError): self.run_fixture()
        self.response=lambda a,ev:w.Response(a.identity,ev[:-1])
        with self.assertRaises(ValueError): self.run_fixture()
        self.response=lambda a,ev:w.Response(a.identity,ev)
        self.cleanup_error=True
        with self.assertRaises(RuntimeError): self.run_fixture()
        self.assertEqual(self.events,["admit","run","cleanup"]*3)
        with worker_lease(self.f.fd): pass

    def test_final_checkpoint_and_deadline_recheck(self):
        clock=[0]
        self.hook=lambda a,i,stop:clock.__setitem__(0,61)
        with patch.object(w,"monotonic",side_effect=lambda:clock[0]):
            with self.assertRaises(InterruptedError): self.run_fixture()
        def corrupt(a,i,stop):
            self.f.db.execute("UPDATE knowledge_library_checkpoints SET checkpoint_sha256=? WHERE identity=? AND ordinal=1",
                             ("f"*64,self.sources[0].expected_job_sha256))
            self.f.db.commit()
        self.hook=corrupt
        with self.assertRaises(ValueError): self.run_fixture()
        self.assertEqual(self.events,["admit","run","cleanup"]*2)
        with worker_lease(self.f.fd): pass

    def test_source_changed_during_inference_denies_result(self):
        path=self.f.volume/self.sources[0].claim.entry.path.decode()
        original=path.read_bytes()
        before=self.f.path.read_bytes()
        def change(a,i,stop):
            path.write_bytes(original+b"\n")
        self.hook=change
        with self.assertRaises(PermissionError):
            self.run_fixture()
        self.assertEqual(self.events,["admit","run","cleanup"])
        self.assertEqual(self.f.path.read_bytes(),before)
        with worker_lease(self.f.fd): pass

    def test_source_replaced_during_cleanup_denies_result(self):
        path=self.f.volume/self.sources[0].claim.entry.path.decode()
        original=path.read_bytes()
        @contextmanager
        def admission(attempt,stop,deadline):
            yield self.runner
            path.rename(path.with_suffix(".old"))
            path.write_bytes(original)
        with self.assertRaises(PermissionError):
            self.run_fixture(admission=admission)
        with worker_lease(self.f.fd): pass

    def test_final_recheck_does_not_consume_new_payload_grant(self):
        with patch.object(reader,"_read_exact",wraps=reader._read_exact) as read:
            result=self.run_fixture()
        self.assertEqual(read.call_count,4)
        self.assertEqual(result.ranking.eligible_occurrences,6)
