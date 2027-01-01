"""Project-linked Dot proposals, real SQLite and Guardian; no model execution."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase

from nexus.agents import AgentTasks
from nexus.dot_dispatch import ReviewBook, binding_for, check_binding, issue_permission, validate_binding
from nexus.guardian import RuntimeGuardian, Policy
from nexus.project_dot import require_intent
from nexus.projects import ProjectStore


MODEL = "local:test@" + "a" * 64
ACTIONS = frozenset({"projects.read", "projects.propose", "projects.review", "projects.control",
                     "projects.run", "agents.read", "agents.write", "agents.run", "models.read",
                     "resources.read", "chat.generate", "guardian.stop", "guardian.resume"})


class ProjectDotTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "fixture.db"
        sqlite3.connect(path).close()
        self.g = RuntimeGuardian(path, Policy(allowed=ACTIONS))
        self.projects = ProjectStore(path)
        self.agents = AgentTasks(path)
        tasks = [{"key":"prepare","title":"Prepare","acceptance":"Checked","depends_on":[],
                  "kind":"manual","arguments":{}},
                 {"key":"review","title":"Review","acceptance":"Checked","depends_on":["prepare"],
                  "kind":"agent","arguments":{"role":"reviewer","goal":"Review synthetic scope"}}]
        self.project = self.projects.create(self.g, "Private project objective", tasks, {"max_attempts":2})["id"]
        self.projects.transition(self.g, self.project, "approve", True)
        self.assertNotIn("dot_handoff", self.projects.get(self.g, self.project)["coordination"]["tasks"][1])
        self.projects.finish(self.g, self.project, "prepare", "Private acceptance note", True)
        self.proposal = self.projects.get(self.g, self.project)["coordination"]["tasks"][1]["dot_handoff"]
        self.ref = self.proposal["project_ref"]
        self.goal = self.proposal["goal"]

    def receipt(self):
        return {"agent":"reviewer","provider":"ollama","model":MODEL,"skill":None,
                "goal_sha256":sha256(self.goal.encode()).hexdigest(),"agent_revision":0,"model_revision":1,
                "guardian_epoch":self.g.epoch,"review_only":True,"authorization_to_execute":False,
                "queued":False,"inference_executed":False}

    def binding(self):
        return binding_for(self.g, self.receipt(), "b"*32, project_ref=self.ref)

    def test_preview_is_read_only_and_minimizes_data(self):
        self.assertFalse(self.proposal["authorization_to_execute"])
        self.assertNotIn("Private project objective", self.goal)
        self.assertNotIn("Private acceptance note", self.goal)
        with closing(self.agents.connect()) as db:
            db.execute("BEGIN")
            self.assertEqual(require_intent(db,self.ref,"reviewer",self.goal),self.proposal)
            with self.assertRaises(PermissionError):
                require_intent(db,self.ref,"planner",self.goal)
            with self.assertRaises(PermissionError):
                require_intent(db,self.ref,"reviewer",self.goal+" changed")
        self.assertEqual(self.agents.list(),[])
        self.assertEqual(self.projects.get(self.g,self.project)["attempts_used"],0)

    def test_review_context_cannot_be_removed_or_replayed(self):
        book = ReviewBook()
        args = {"agent":"reviewer","provider":"ollama","model":MODEL,"skill":None,"goal":self.goal}
        reviewed = book.issue(self.g,self.receipt(),project_ref=self.ref)
        with self.assertRaises(PermissionError):
            book.consume(self.g,reviewed["review_id"],**args)
        with self.assertRaises(PermissionError):
            book.consume(self.g,reviewed["review_id"],project_ref=self.ref,**args)
        reviewed = book.issue(self.g,self.receipt(),project_ref=self.ref)
        self.assertEqual(book.consume(self.g,reviewed["review_id"],project_ref=self.ref,**args),self.receipt())
        with self.assertRaises(PermissionError):
            book.consume(self.g,reviewed["review_id"],project_ref=self.ref,**args)

    def test_one_task_only_and_stale_queue_denial(self):
        binding = self.binding()
        with self.assertRaises(PermissionError):
            issue_permission(self.g,binding)
        with self.assertRaises(ValueError):
            validate_binding({**binding,"permission_id":"e"*32})
        with self.assertRaises(ValueError):
            validate_binding({**binding,"skill":"normalize@1"})
        self.projects.transition(self.g,self.project,"pause",True)
        with self.assertRaises(PermissionError):
            self.agents.submit_dot("reviewer",self.goal,binding)
        self.assertEqual(self.agents.list(),[])

    def test_project_changes_deny_admission_and_final_publication(self):
        binding = self.binding()
        queued = self.agents.submit_dot("reviewer",self.goal,binding)
        ident = queued["id"]
        self.assertEqual(queued["dot"]["project_ref"],self.ref)
        check_binding(self.g,self.agents,ident,queued,binding,None,None,check_model=False)
        self.assertTrue(self.agents.transition(ident,"queued","running",dot_review=binding["review_id"]))
        self.projects.transition(self.g,self.project,"pause",True)
        with self.assertRaises(PermissionError):
            check_binding(self.g,self.agents,ident,self.agents.get(ident),binding,None,None,check_model=False)
        with self.assertRaises(PermissionError):
            self.agents.transition(ident,"running","completed","Result",dot_review=binding["review_id"])
        self.assertIsNone(self.agents.get(ident)["result"])
        self.assertEqual(self.projects.get(self.g,self.project)["attempts_used"],0)

    def test_finished_dot_never_accepts_project_result(self):
        binding = self.binding()
        task = self.agents.submit_dot("reviewer",self.goal,binding)
        ident = task["id"]
        self.assertTrue(self.agents.transition(ident,"queued","running",dot_review=binding["review_id"]))
        self.assertTrue(self.agents.transition(ident,"running","completed","Synthetic proposal",dot_review=binding["review_id"]))
        self.assertEqual(self.agents.get(ident)["dot"]["project_ref"],self.ref)
        state = self.projects.get(self.g,self.project)
        self.assertEqual(state["tasks"][1]["state"],"pending")
        self.assertEqual(state["attempts_used"],0)
        self.assertEqual(state["completed"],1)

    def report(self):
        return self.projects.delegation_evidence(self.g, self.project)

    def delegated(self):
        binding = self.binding()
        ident = self.agents.submit_dot("reviewer", self.goal, binding)["id"]
        self.assertTrue(self.agents.transition(ident, "queued", "running", dot_review=binding["review_id"]))
        self.assertTrue(self.agents.transition(ident, "running", "completed", "Secret proposal",
                                               dot_review=binding["review_id"]))
        return ident

    def test_receipt_is_private_stable_and_separate(self):
        ident = self.delegated()
        report = self.report()
        self.assertEqual(report, self.report())
        self.assertFalse(report["authorization_to_execute"])
        self.assertEqual(report["formal"][0]["attempts"], 0)
        dot, = report["advisory"]
        self.assertEqual(dot["execution_id"], ident)
        self.assertTrue(dot["checkpoint_matches"])
        self.assertEqual([e["state"] for e in dot["events"]], ["queued","running","completed"])
        self.assertRegex(dot["receipt_sha256"], "^[a-f0-9]{64}$")
        for secret in ("Secret proposal", "Private", "Review synthetic", "b"*32, self.g.instance, MODEL):
            self.assertNotIn(secret, json.dumps(report))
        self.projects.transition(self.g, self.project, "pause", True)
        later = self.report()["advisory"][0]
        self.assertFalse(later["checkpoint_matches"])
        self.assertEqual(later["receipt_sha256"], dot["receipt_sha256"])
        other = self.projects.create(self.g, "Other", [dict(key="manual", title="Other",
            acceptance="OK", depends_on=[], kind="manual", arguments={})])["id"]
        self.assertEqual(self.projects.delegation_evidence(self.g, other)["advisory"], [])

    def test_incomplete_or_contradictory_trace(self):
        ident = self.delegated()
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM agent_execution_events WHERE state='queued'")
        dot, = self.report()["advisory"]
        self.assertFalse(dot["trace_complete"])
        self.assertIsNone(dot["receipt_sha256"])
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_execution_events SET agent='planner' WHERE task_id=?", (ident,))
        self.assertEqual(self.report()["invalid_bindings"], 1)
        self.assertEqual(self.report()["advisory"], [])

    def test_interruption_by_specialist_control(self):
        binding = self.binding()
        ident = self.agents.submit_dot("reviewer", self.goal, binding)["id"]
        self.agents.transition(ident, "queued", "running", dot_review=binding["review_id"])
        with closing(self.agents.connect()) as db, db:
            self.agents.controls._set(db, "agent", "reviewer", False)
        self.assertEqual(self.report()["advisory"][0]["state"], "stopping")
        self.assertTrue(self.agents.transition(ident, "stopping", "interrupted"))
        dot, = self.report()["advisory"]
        self.assertTrue(dot["trace_complete"])
        self.assertIsNone(dot["receipt_sha256"])

    def test_cancellation_and_altered_goal(self):
        ident = self.agents.submit_dot("reviewer", self.goal, self.binding())["id"]
        self.assertTrue(self.agents.cancel(ident))
        dot, = self.report()["advisory"]
        self.assertEqual(dot["state"], "cancelled")
        self.assertIsNone(dot["receipt_sha256"])
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_tasks SET goal='changed' WHERE id=?", (ident,))
        self.assertEqual(self.report()["invalid_bindings"], 1)

    def test_evidence_requires_both_reads(self):
        for action in ("agents.read", "projects.read"):
            with patch.object(self.g, "policy", Policy(ACTIONS - {action})):
                with self.assertRaises(PermissionError):
                    self.report()

    def test_restart_preserves_project_dot_evidence_without_reusing_consent(self):
        queued = self.binding()
        running = dict(queued, review_id="d"*32)
        first = self.agents.submit_dot("reviewer", self.goal, queued)["id"]
        second = self.agents.submit_dot("reviewer", self.goal, running)["id"]
        self.assertTrue(self.agents.transition(second, "queued", "running", dot_review=running["review_id"]))
        guardian = RuntimeGuardian(self.agents.path, Policy(allowed=ACTIONS))
        reopened = ProjectStore(self.agents.path)
        self.agents.close()
        agents = AgentTasks(self.agents.path)
        for ident, binding in ((first, queued), (second, running)):
            stored = agents.get(ident)
            self.assertEqual(stored["state"], "interrupted")
            self.assertIsNone(stored["result"])
            self.assertFalse(agents.resume(ident))
            with self.assertRaises(PermissionError):
                check_binding(guardian, agents, ident, stored, binding, None, None, check_model=False)
        report = reopened.delegation_evidence(guardian, self.project)
        self.assertEqual({item["execution_id"] for item in report["advisory"]}, {first, second})
        for item in report["advisory"]:
            self.assertTrue(item["trace_complete"])
            self.assertIsNone(item["receipt_sha256"])
        self.assertEqual(report["formal"][0]["attempts"], 0)

    def test_last_admission_is_atomic_across_stores_and_survives_restart(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from nexus.agent_budget import BudgetConflict
        prior = self.agents.submit_dot("reviewer", self.goal, self.binding())["id"]
        self.assertTrue(self.agents.cancel(prior))
        peer = AgentTasks(self.agents.path)
        barrier = Barrier(2)

        def attempt(store, review):
            binding = dict(self.binding(), review_id=review*32)
            barrier.wait(5)
            try:
                return store.submit_dot("reviewer", self.goal, binding)["id"]
            except BudgetConflict as error:
                self.assertEqual(error.reason, "advisory")
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [self.agents, peer], ["d", "e"]))
        self.assertEqual(results.count(None), 1)
        self.assertEqual(len(self.agents.list()), 2)
        peer.close()
        self.agents.close()
        reopened = AgentTasks(self.agents.path)
        with closing(reopened.connect()) as db, db:
            db.execute("DELETE FROM agent_execution_events")
        self.assertEqual(self.report()["advisory_budget"], {"limit":2,"used":2,"remaining":0})
        self.assertEqual(self.projects.get(self.g,self.project)["attempts_used"],0)
        with self.assertRaises(BudgetConflict):
            reopened.submit_dot("reviewer", self.goal, dict(self.binding(),review_id="f"*32))

    def test_consultations_outside_report_window_still_count(self):
        import uuid
        self.delegated()
        ordinary = self.binding()
        ordinary.pop("project_ref")
        with closing(self.agents.connect()) as db, db:
            # Unrelated, nonproject Dots push the admission out of the visible window.
            for _ in range(2000):
                task, review = str(uuid.uuid4()), uuid.uuid4().hex
                db.execute("INSERT INTO agent_tasks VALUES(?,?,?,'cancelled',NULL,?)",
                           (task,"reviewer",self.goal,"2026-12-31T00:00:00+00:00"))
                db.execute("INSERT INTO agent_dot_bindings VALUES(?,?,?)",
                           (task,review,json.dumps(dict(ordinary,review_id=review))))
        report = self.report()
        self.assertTrue(report["window_limited"])
        self.assertEqual(report["advisory"], [])
        self.assertEqual(report["advisory_budget"], {"limit":2,"used":1,"remaining":1})

    def test_malformed_binding_does_not_grant_capacity(self):
        from nexus.agent_budget import BudgetConflict
        ident = self.delegated()
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_dot_bindings SET intent='{' WHERE task_id=?", (ident,))
        self.assertIsNone(self.report()["advisory_budget"])
        with self.assertRaises(BudgetConflict):
            self.agents.submit_dot("reviewer", self.goal, dict(self.binding(),review_id="f"*32))

    def test_guardian_stop_rejects_project_dot(self):
        binding = self.binding()
        task = self.agents.submit_dot("reviewer",self.goal,binding)
        self.g.set_stopped(True)
        self.g.set_stopped(False)
        with self.assertRaises(PermissionError):
            check_binding(self.g,self.agents,task["id"],task,binding,None,None,check_model=False)


from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
import json
from types import SimpleNamespace


class ProjectDotHttpTests(IsolatedAsyncioTestCase):
    async def test_consent_dispatch_and_drift_through_http(self):
        import httpx
        from fastapi import FastAPI
        from nexus.agents_api import router
        fixture = ProjectDotTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        g, agents, projects = fixture.g, fixture.agents, fixture.projects
        app = FastAPI()
        app.include_router(router)
        from nexus.projects_api import router as project_router
        app.include_router(project_router)
        app.state.projects = projects
        app.state.core = SimpleNamespace(guardian=g)
        app.state.agents = agents
        app.state.memory = object()
        app.state.skills = None
        app.state.db = agents.path
        profile = {"name":"local:test","digest":"a"*64,"tasks":["planning"],"context_tokens":4096,
                   "quantization":"test","device":"cpu","ram_mib":128,"vram_mib":0,"quality":2,"latency":2}
        catalog = SimpleNamespace(list=lambda _: [{"identity":MODEL,"profile":profile,"revision":1}])
        provider = SimpleNamespace(installed=AsyncMock(return_value=[{"name":"local:test","digest":"a"*64}]))
        ram = {"available":4*1024**3,"total":8*1024**3}
        calls = []
        drift = False

        def handler(request):
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "local:test")
            self.assertEqual(payload["tools"], [])
            calls.append(payload)
            if drift:
                projects.transition(g,fixture.project,"pause",True)
            return httpx.Response(200,json={"model":"local:test","done":True,
                                           "prompt_eval_count":44,"eval_count":9,
                                           "message":{"content":"Synthetic proposal"}})

        with patch("nexus.model_router_api.model_catalog",return_value=catalog), \
             patch("nexus.model_router_api.local_provider",return_value=provider), \
             patch("nexus.model_router_execution.OllamaCatalog",return_value=provider), \
             patch("nexus.agents_api.check_resources"), \
             patch("nexus.dot_preflight.snapshot",return_value={"ram":ram}), \
             patch("nexus.dot_preflight.gpu_snapshot",return_value=[]), \
             patch("nexus.model_router_execution.snapshot",return_value={"ram":ram}), \
             patch("nexus.model_router_execution.gpu_snapshot",return_value=[]), \
             patch("nexus.agent_planning.snapshot",return_value={"ram":ram}), \
             patch("nexus.agent_planning.supports_local_attachment",new=AsyncMock(return_value=True)), \
             patch("nexus.agent_planning.client",side_effect=lambda: httpx.AsyncClient(
                 base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler))):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://fixture") as client:
                path = "/api/v1/agents/dots/"
                body = {"agent":"reviewer","provider":"ollama","model":MODEL,"skill":None,
                        "goal":fixture.goal,"confirmed":True,"project_ref":fixture.ref}
                reply = await client.post(path+"preview",json=body)
                self.assertEqual(reply.status_code,200,reply.text)
                self.assertEqual(calls,[])
                self.assertEqual(agents.list(),[])
                dispatch = {**body,"review_id":reply.json()["review_id"]}
                denied = await client.post(path+"dispatch",json={**dispatch,"permission_mode":"always"})
                self.assertEqual(denied.status_code,403,denied.text)
                denied = await client.post(path+"dispatch",json={k:v for k,v in dispatch.items() if k!="project_ref"})
                self.assertEqual(denied.status_code,403,denied.text)
                self.assertEqual(agents.list(),[])
                reply = await client.post(path+"preview",json=body)
                self.assertEqual(reply.status_code,200,reply.text)
                dispatch["review_id"] = reply.json()["review_id"]
                done = await client.post(path+"dispatch",json=dispatch)
                self.assertEqual(done.status_code,200,done.text)
                self.assertEqual(done.json()["dot"]["project_ref"],fixture.ref)
                self.assertEqual(done.json()["result"],"Synthetic proposal")
                self.assertEqual(projects.get(g,fixture.project)["attempts_used"],0)
                reply = await client.post(path+"preview",json=body)
                self.assertEqual(reply.status_code,200,reply.text)
                dispatch["review_id"] = reply.json()["review_id"]
                drift = True
                denied = await client.post(path+"dispatch",json=dispatch)
                self.assertEqual(denied.status_code,403,denied.text)
                self.assertEqual(len(calls),2)
                self.assertEqual(agents.list()[0]["state"],"failed")
                self.assertIsNone(agents.list()[0]["result"])
                self.assertEqual(projects.get(g,fixture.project)["attempts_used"],0)

                evidence = await client.get(f"/api/v1/projects/{fixture.project}/delegations")
                self.assertEqual(evidence.status_code, 200, evidence.text)
                failed, completed = evidence.json()["advisory"]
                self.assertEqual(failed["state"], "failed")
                self.assertIsNone(failed["receipt_sha256"])
                self.assertEqual(completed["execution_id"], done.json()["id"])
                self.assertEqual(completed["usage"]["calls"], 1)
                self.assertEqual(completed["usage"]["input_tokens"], 44)
                self.assertEqual(completed["usage"]["output_tokens"], 9)
                self.assertGreater(completed["usage"]["wall_us"], 0)
                self.assertEqual(failed["usage"]["calls"], 1)
                self.assertIsNone(failed["usage"]["output_tokens"])
                specialist = await client.get("/api/v1/agents/evidence/reviewer")
                self.assertEqual(specialist.status_code, 200, specialist.text)
                totals = specialist.json()["usage"]
                self.assertEqual(totals["calls"], 2)
                self.assertEqual(totals["output_samples"], 1)
                self.assertEqual(totals["output_us"], completed["usage"]["wall_us"])
                self.assertEqual(totals["wall_us"], failed["usage"]["wall_us"] + totals["output_us"])
                self.assertNotIn("Synthetic proposal", specialist.text)
                self.assertFalse(completed["checkpoint_matches"])
                self.assertNotIn("Synthetic proposal", evidence.text)

                # R8: a rejected consultation must not consume a formal attempt.
                # Resume and approve the built-in specialist separately.
                root = f"/api/v1/projects/{fixture.project}"
                paused = (await client.get(root)).json()
                self.assertEqual(paused["state"], "paused")
                resume = await client.post(root+"/control/resume", json={
                    "confirmed": True, "expected_checkpoint": paused["recovery"]["resume"]})
                self.assertEqual(resume.status_code, 200, resume.text)
                batch = {"confirmed": True, "keys": ["review"], "expected_checkpoint": fixture.ref["checkpoint"]}
                rejected = await client.post(root+"/batch", json=batch)
                self.assertEqual(rejected.status_code, 409)
                current = (await client.get(root)).json()
                self.assertEqual(current["attempts_used"], 0)
                # New checkpoint, same project. Neither failure nor resume refunds a consultation.
                self.assertEqual(evidence.json()["advisory_budget"], {"used":2, "limit":2, "remaining":0})
                proposal = current["coordination"]["tasks"][1]["dot_handoff"]
                fresh = {**body, "goal":proposal["goal"], "project_ref":proposal["project_ref"]}
                probes = provider.installed.await_count
                exhausted = await client.post(path+"preview", json=fresh)
                self.assertEqual(exhausted.status_code, 409)
                self.assertEqual(provider.installed.await_count, probes)
                self.assertEqual(len(g.audit(decision="deny",action="agents.budget.preview.advisory")),1)
                self.assertEqual(len(agents.list()), 2)
                batch["expected_checkpoint"] = current["coordination"]["state_sha256"]
                with patch("nexus.resources.snapshot", return_value={"ram":ram}):
                    executed = await client.post(root+"/batch", json=batch)
                self.assertEqual(executed.status_code, 200, executed.text)
                self.assertEqual(executed.json()["attempts_used"], 1)
                before = (await client.get(root+"/delegations")).json()
                formal, = before["formal"]
                self.assertEqual(formal["state"], "awaiting_review")
                self.assertRegex(formal["receipt_sha256"], "^[a-f0-9]{64}$")
                self.assertNotEqual(formal["receipt_sha256"], completed["receipt_sha256"])
                accepted = await client.post(root+"/tasks/review/accept",
                                             json={"confirmed": True,"note":"Fixture acceptance"})
                self.assertEqual(accepted.status_code, 200, accepted.text)
                self.assertEqual(accepted.json()["state"], "completed")
                after = (await client.get(root+"/delegations")).json()
                self.assertEqual(after["formal"][0]["receipt_sha256"], formal["receipt_sha256"])
                self.assertEqual(after["advisory"], before["advisory"])
                self.assertNotIn("Fixture acceptance", json.dumps(after))
                self.assertEqual(len(calls), 2)
                g.set_stopped(True)
                self.assertEqual((await client.get(root+"/delegations")).status_code, 403)
