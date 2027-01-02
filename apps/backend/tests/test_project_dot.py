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
        self.start_project()

    def start_project(self, **limits):
        tasks = [{"key":"prepare","title":"Prepare","acceptance":"Checked","depends_on":[],
                  "kind":"manual","arguments":{}},
                 {"key":"review","title":"Review","acceptance":"Checked","depends_on":["prepare"],
                  "kind":"agent","arguments":{"role":"reviewer","goal":"Review synthetic scope"}}]
        self.project = self.projects.create(self.g, "Private project objective", tasks, {"max_attempts":2, **limits})["id"]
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

    def test_dot_validation_uses_one_snapshot_after_writer_commits(self):
        from nexus import project_evidence
        from nexus.agent_controls import DEFAULT_PROFILE
        from nexus.agent_usage import measure

        self.start_project(dot_tokens=4608)
        binding = self.binding()
        ident = self.agents.submit_dot("reviewer", self.goal, binding)["id"]
        self.begin_call(ident)
        with measure(self.agents, ident, 512) as observe:
            observe(20, 2)
        self.assertTrue(self.agents.transition(ident, "running", "completed", "Private",
                                               dot_review=binding["review_id"]))
        original = self.report()
        verify = project_evidence.advisory

        def change_during_validation(*args):
            with closing(sqlite3.connect(self.projects.path, timeout=0)) as writer, writer:
                writer.execute("BEGIN EXCLUSIVE")
                writer.execute("DELETE FROM agent_execution_events WHERE task_id=? AND state='queued'", (ident,))
                writer.execute("DELETE FROM agent_inference_usage WHERE task_id=?", (ident,))
            self.agents.controls.configure("reviewer", dict(DEFAULT_PROFILE, context_tokens=512, output_tokens=32), 0)
            return verify(*args)

        with patch.object(project_evidence, "advisory", side_effect=change_during_validation) as called:
            self.assertEqual(self.report(), original)
            called.assert_called_once()
        self.assertIsNotNone(original["advisory"][0]["receipt_sha256"])
        self.assertEqual(original["advisory"][0]["usage"]["input_tokens"], 20)
        self.assertEqual(original["dot_budget"]["required_tokens"], {"reviewer": 4608})
        fresh = self.report()
        self.assertEqual(fresh["dot_budget"]["required_tokens"], {"reviewer": 544})
        self.assertIsNone(fresh["advisory"][0]["receipt_sha256"])
        self.assertNotIn("usage", fresh["advisory"][0])
        self.assertEqual(fresh["dot_budget"]["tokens"]["used"], 22)

    def test_private_inputs_are_unreferenced_before_final_authorization(self):
        import gc
        from weakref import ref

        class ObservedState(dict):
            pass

        self.delegated()
        expected = self.report()
        detail = self.projects.detail
        authorize = self.g.authorized_publication
        captured = []
        checked = []

        def record(db, key):
            state = ObservedState(detail(db, key))
            captured.append(ref(state))
            return state

        def check(epoch, actions):
            self.assertEqual(len(captured), 1)
            gc.collect()
            # Both the local state and EvidenceSnapshot hold this object.
            self.assertTrue(captured[0]() is None, "private project inputs retained during publication")
            checked.append(True)
            return authorize(epoch, actions)

        with patch.object(self.projects, "detail", record), patch.object(
                self.g, "authorized_publication", check):
            self.assertEqual(self.report(), expected)
        self.assertEqual(checked, [True])

    def test_retention_keeps_releases_and_consumption_outside_detail_window(self):
        from uuid import uuid4
        from nexus.agent_usage import measure

        self.start_project(max_attempts=60, dot_tokens=60*4608, dot_time_seconds=1200)
        for index in range(60):
            binding = dict(self.binding(), review_id=uuid4().hex)
            task = self.agents.submit_dot("reviewer", self.goal, binding)["id"]
            if index % 2:
                self.assertTrue(self.agents.cancel(task))
            else:
                self.begin_call(task)
                with patch("nexus.agent_usage.monotonic_ns", side_effect=[0, 2_000_000]):
                    with measure(self.agents, task, 512) as observe:
                        observe(20, 2)
                self.assertTrue(self.agents.transition(task, "running", "completed", "Private"*500,
                                                       dot_review=binding["review_id"]))
        before = self.report()
        self.assertEqual(sum(bool(row["receipt_sha256"]) for row in before["advisory"]), 25)
        with closing(self.agents.connect()) as db, db:
            db.executemany("""INSERT INTO agent_tasks VALUES
                              (?,'planner','Synthetic','cancelled',NULL,datetime('now'))""",
                           ((str(uuid4()),) for _ in range(2000)))
            db.execute("DELETE FROM agent_inference_usage")
        after = self.report()
        self.assertEqual(after["checkpoint"], before["checkpoint"])
        self.assertEqual(after["dot_budget"], before["dot_budget"])
        self.assertEqual(after["advisory_budget"], {"used": 60, "limit": 60, "remaining": 0})
        self.assertEqual(len(after["advisory"]), 50)
        self.assertTrue(after["window_limited"])
        self.assertIsNone(after["specialist_audit"]["issue"])
        group, = after["specialist_audit"]["groups"]
        self.assertEqual((group["released"], group["measured"], group["trace_gaps"]), (30, 30, 60))
        self.assertEqual((group["tokens"], group["wall_us"], group["held"]), (660, 60000, 0))
        for dot in after["advisory"]:
            self.assertFalse(dot["trace_complete"])
            self.assertIsNone(dot["receipt_sha256"])
            self.assertNotIn("usage", dot)
            self.assertEqual("reservation_release" in dot, dot["state"] == "cancelled")
        self.assertEqual(self.report(), after)

    def test_invalid_binding_cannot_publish_captured_measurements(self):
        from nexus.agent_usage import measure
        ident = self.delegated()
        with measure(self.agents, ident, 512) as observe:
            observe(54321, 2)
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_tasks SET goal='Drift' WHERE id=?", (ident,))
        report = self.report()
        self.assertEqual(report["invalid_bindings"], 1)
        self.assertEqual(report["advisory"], [])
        self.assertEqual(report["specialist_audit"], {"issue": "binding", "groups": []})
        self.assertNotIn("input_tokens", json.dumps(report))
        self.assertNotIn(ident, json.dumps(report))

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
        self.assertEqual(self.report()["specialist_audit"],dict(issue="admissions",groups=[]))
        with self.assertRaises(BudgetConflict):
            self.agents.submit_dot("reviewer", self.goal, dict(self.binding(),review_id="f"*32))

    def test_limits_are_opt_in_and_strict(self):
        from nexus.projects import validate_plan
        self.assertNotIn("dot_budget", self.report())
        for field, maximum in (("dot_time_seconds",7200), ("dot_tokens",276480)):
            self.assertNotIn(field, validate_plan(None, []))
            self.assertEqual(validate_plan({field:maximum}, [])[field], maximum)
            for bad in (True, False, None, 0, -1, 1.5, "10", maximum+1):
                with self.assertRaises(ValueError):
                    validate_plan({field:bad}, [])

    def begin_call(self, ident):
        from nexus.project_dot_budget import begin_dispatch
        binding = self.agents.dot_binding(ident)
        self.assertTrue(self.agents.transition(ident, "queued", "running", dot_review=binding["review_id"]))
        begin_dispatch(self.agents, ident, binding)

    def test_only_resources_released_after_concurrent_admission_cancel_and_restart(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from nexus.agent_budget import BudgetConflict
        self.start_project(dot_tokens=4608)
        peer = AgentTasks(self.agents.path)
        barrier = Barrier(2)

        def attempt(store, review):
            binding = dict(self.binding(), review_id=review*32)
            barrier.wait(5)
            try:
                return store.submit_dot("reviewer", self.goal, binding)["id"]
            except BudgetConflict as error:
                self.assertEqual(error.reason, "dot_tokens")
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [self.agents, peer], ["d", "e"]))
        self.assertEqual(results.count(None), 1)
        self.assertTrue(self.agents.cancel(next(t for t in results if t)))
        self.agents.close()
        peer.close()
        self.agents = AgentTasks(self.agents.path)
        self.assertEqual(self.report()["advisory_budget"]["remaining"], 1)
        budget = self.report()["dot_budget"]
        self.assertEqual((budget["held"], budget["released"]), (0, 1))
        self.assertEqual(budget["tokens"]["remaining"], 4608)
        self.agents.submit_dot("reviewer", self.goal, dict(self.binding(),review_id="f"*32))
        self.assertEqual(len(self.agents.list()), 2)
        self.assertEqual(self.report()["advisory_budget"]["remaining"],0)
        self.assertEqual(self.report()["dot_budget"]["tokens"]["remaining"],0)

    def test_profile_changes_update_the_reservation_needed(self):
        from nexus.agent_controls import DEFAULT_PROFILE
        self.start_project(dot_tokens=544)
        self.assertEqual(self.report()["dot_budget"]["required_tokens"]["reviewer"],4608)
        self.agents.controls.configure("reviewer", dict(DEFAULT_PROFILE,context_tokens=512,output_tokens=32),0)
        self.assertEqual(self.report()["dot_budget"]["required_tokens"]["reviewer"],544)
        binding = dict(self.binding(),agent_revision=self.agents.controls.ticket("reviewer"))
        self.agents.submit_dot("reviewer",self.goal,binding)
        self.assertEqual(self.report()["dot_budget"]["tokens"]["remaining"],0)

    def test_elapsed_threshold_retention_and_final_time_slice(self):
        from nexus.agent_controls import DEFAULT_PROFILE
        from nexus.agent_usage import measure
        from nexus.project_dot_budget import runtime_profile, settle
        self.start_project(dot_time_seconds=5, dot_tokens=10000)
        ident = self.agents.submit_dot("reviewer", self.goal, self.binding())["id"]
        profile = runtime_profile(self.agents, ident, self.project, DEFAULT_PROFILE)
        self.assertEqual(profile["timeout_seconds"], 5)
        self.begin_call(ident)
        with patch("nexus.agent_usage.monotonic_ns",side_effect=[0,4000000000]):
            with measure(self.agents,ident,512) as observe:
                observe(11, 2)
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM agent_inference_usage")
            settle(db,ident,1,0,0)  # A duplicate must not refund the first measurement.
        budget = self.report()["dot_budget"]
        self.assertEqual(budget["wall_us"],dict(limit=5000000, used=4000000, remaining=1000000, warning=True))
        self.assertEqual(budget["tokens"],dict(limit=10000, used=13, remaining=9987, warning=False))
        self.assertEqual(budget["held"], 0)
        second = self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="e"*32))["id"]
        self.assertEqual(runtime_profile(self.agents,second,self.project,DEFAULT_PROFILE)["timeout_seconds"],1)
        self.assertEqual(self.report()["dot_budget"]["wall_us"]["remaining"],0)

    def test_partial_usage_debits_reservation_without_fabricating_tokens(self):
        from nexus.agent_budget import BudgetConflict
        from nexus.agent_usage import measure
        self.start_project(dot_tokens=5760)
        ident = self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(ident)
        with measure(self.agents,ident,512) as observe:
            observe(True, 2)
        report = self.report()
        self.assertIsNone(report["advisory"][0]["usage"]["input_tokens"])
        self.assertEqual(report["dot_budget"]["partial"],1)
        self.assertEqual(report["dot_budget"]["tokens"],dict(limit=5760,used=4608,remaining=1152,warning=True))
        with self.assertRaises(BudgetConflict) as denied:
            self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="e"*32))
        self.assertEqual(denied.exception.reason, "dot_tokens")

    def test_write_failure_and_missing_reservation_fail_closed(self):
        from nexus.agent_budget import BudgetConflict
        from nexus.agent_usage import measure
        from nexus.project_dot_budget import runtime_profile
        from nexus.agent_controls import DEFAULT_PROFILE
        self.start_project(dot_time_seconds=1)
        ident = self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(ident)
        with patch.object(self.agents,"connect",side_effect=sqlite3.OperationalError), self.assertLogs("nexus.agent_usage"):
            with measure(self.agents,ident,512) as observe:
                observe(1,2)
        self.assertEqual(self.report()["dot_budget"]["held"],1)
        with self.assertRaises(BudgetConflict) as denied:
            self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="e"*32))
        self.assertEqual(denied.exception.reason, "dot_time")
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM project_dot_reservations")
        self.assertIsNone(self.report()["dot_budget"])
        self.assertEqual(self.report()["specialist_audit"],dict(issue="ledger",groups=[]))
        with self.assertRaises(BudgetConflict):
            runtime_profile(self.agents,ident,self.project,DEFAULT_PROFILE)
        with self.assertRaises(BudgetConflict) as denied:
            self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="e"*32))
        self.assertEqual(denied.exception.reason,"dot_ledger")

    def test_project_isolation_and_provider_overrun(self):
        from nexus.agent_usage import measure
        from nexus.agent_budget import BudgetConflict
        self.start_project(dot_tokens=4608)
        ident = self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(ident)
        with measure(self.agents,ident,512) as observe:
            observe(4608, 2)
        self.assertEqual(self.report()["dot_budget"]["tokens"]["used"],4610)
        with self.assertRaises(BudgetConflict):
            self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="e"*32))
        self.start_project(dot_tokens=4608)
        self.assertEqual(self.report()["dot_budget"]["tokens"]["remaining"],4608)
        self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="f"*32))
        self.assertEqual(self.report()["dot_budget"]["tokens"]["remaining"],0)

    def test_orphan_before_send_releases_exactly_once_and_retains_evidence(self):
        from nexus.project_dot_budget import settle
        self.start_project(dot_tokens=4608,dot_time_seconds=12)
        ident = self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.agents.transition(ident,"queued","running",dot_review=self.binding()["review_id"])
        peer = AgentTasks(self.agents.path)
        self.addCleanup(peer.close)
        self.assertEqual(peer.recover_abandoned(),0)
        self.assertEqual(self.report()["dot_budget"]["released"],0)
        self.agents.close()
        self.assertEqual(peer.recover_abandoned(),1)
        self.assertEqual(peer.recover_abandoned(),0)
        evidence = self.report()
        dot, = evidence["advisory"]
        release = dot["reservation_release"]
        self.assertEqual(release["reason"],"interrupted")
        self.assertEqual((release["wall_us"],release["tokens"]),(12000000,4608))
        self.assertIsNone(dot["receipt_sha256"])
        self.assertNotIn("usage",dot)
        self.assertEqual(evidence["dot_budget"]["wall_us"]["used"],0)
        self.assertEqual(evidence["advisory_budget"]["used"],1)
        with closing(peer.connect()) as db, db:
            settle(db,ident,100,1,2)
            db.execute("DELETE FROM agent_execution_events")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE project_dot_dispatch SET phase='pending' WHERE task_id=?", (ident,))
        self.assertEqual(self.report()["dot_budget"],evidence["dot_budget"])
        self.assertEqual(self.report()["advisory"][0]["reservation_release"], release)
        self.assertFalse(peer.resume(ident))

    def test_started_or_legacy_holds_are_never_inferred_unused(self):
        from nexus.project_dot_budget import begin_dispatch
        from nexus.agent_budget import BudgetConflict
        self.start_project(dot_tokens=9216)
        first = self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(first)
        with self.assertRaises(BudgetConflict):
            begin_dispatch(self.agents,first,self.binding())
        second = self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="d"*32))["id"]
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM project_dot_dispatch WHERE task_id=?", (second,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE project_dot_dispatch SET phase='interrupted' WHERE task_id=?", (first,))
        self.agents.close()
        self.agents=AgentTasks(self.agents.path)
        report=self.report()
        self.assertEqual(report["dot_budget"]["released"],0)
        self.assertEqual(report["dot_budget"]["held"],2)
        self.assertEqual(report["dot_budget"]["tokens"]["remaining"],0)
        for dot in report["advisory"]:
            self.assertEqual(dot["state"],"interrupted")
            self.assertNotIn("reservation_release",dot)
            self.assertEqual(dot["reservation_retained"],"started" if dot["execution_id"]==first else "unknown")

    def test_cancel_and_send_are_mutually_exclusive(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from nexus.project_dot_budget import begin_dispatch
        from nexus.agent_budget import BudgetConflict
        self.start_project(dot_tokens=4608)
        binding=self.binding()
        ident=self.agents.submit_dot("reviewer",self.goal,binding)["id"]
        self.agents.transition(ident,"queued","running",dot_review=binding["review_id"])
        peer=AgentTasks(self.agents.path)
        self.addCleanup(peer.close)
        barrier=Barrier(2)

        def start():
            barrier.wait(5)
            try:
                begin_dispatch(self.agents,ident,binding)
                return True
            except BudgetConflict:
                return False

        with ThreadPoolExecutor(max_workers=1) as pool:
            sent=pool.submit(start)
            barrier.wait(5)
            self.assertTrue(peer.cancel(ident))
            started=sent.result()
        ledger=self.report()["dot_budget"]
        self.assertEqual(ledger["released"],int(not started))
        self.assertEqual(ledger["tokens"]["used"],4608 if started else 0)
        with self.assertRaises(BudgetConflict):
            begin_dispatch(self.agents,ident,binding)

    def test_release_validation_is_outside_read_lock_and_uses_captured_revision(self):
        from nexus import project_dot_budget
        from nexus.agent_budget import BudgetConflict

        self.start_project(dot_tokens=4608)
        task = self.agents.submit_dot("reviewer", self.goal, self.binding())["id"]
        self.assertTrue(self.agents.cancel(task))
        before = self.report()
        self.assertEqual(before["dot_budget"]["released"], 1)
        original = project_dot_budget.sha256
        writes = []

        def change_before_hash(value):
            if not writes:
                with closing(sqlite3.connect(self.projects.path, timeout=0)) as db, db:
                    db.execute("BEGIN EXCLUSIVE")
                    db.execute("UPDATE agent_tasks SET goal='changed' WHERE id=?", (task,))
                writes.append(task)
            return original(value)

        with patch.object(project_dot_budget, "sha256", change_before_hash):
            self.assertEqual(self.report(), before)
        self.assertEqual(writes, [task])
        self.assertIsNone(self.report()["dot_budget"])
        with self.assertRaises(BudgetConflict) as denied:
            self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id="c"*32))
        self.assertEqual(denied.exception.reason, "dot_ledger")

    def test_hidden_release_with_usage_invalidates_all_credits(self):
        from uuid import uuid4
        from nexus.agent_budget import BudgetConflict
        self.start_project(max_attempts=60, dot_tokens=4608)
        tasks = []
        for _ in range(51):
            task = self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id=uuid4().hex))["id"]
            self.assertTrue(self.agents.cancel(task))
            tasks.append(task)
        before = self.report()
        self.assertEqual(before["dot_budget"]["released"], 51)
        self.assertNotIn(tasks[0], [dot["execution_id"] for dot in before["advisory"]])
        with closing(self.agents.connect()) as db, db:
            db.execute("INSERT INTO agent_inference_usage VALUES(NULL,?,1,NULL,NULL)", (tasks[0],))
        after = self.report()
        self.assertIsNone(after["dot_budget"])
        self.assertEqual(after["specialist_audit"], {"issue": "ledger", "groups": []})
        self.assertFalse(any("reservation_release" in dot for dot in after["advisory"]))
        with self.assertRaises(BudgetConflict) as denied:
            self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id="d"*32))
        self.assertEqual(denied.exception.reason, "dot_ledger")

    def test_release_ledger_checks_ownership_even_when_totals_match(self):
        self.start_project(dot_tokens=4608)
        first = self.project
        a = self.agents.submit_dot("reviewer", self.goal, self.binding())["id"]
        self.assertTrue(self.agents.cancel(a))
        self.start_project(dot_tokens=4608)
        b = self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id="c"*32))["id"]
        self.assertTrue(self.agents.cancel(b))
        with closing(self.agents.connect()) as db, db:
            db.executemany("UPDATE project_dot_reservations SET project_id=? WHERE task_id=?",
                           [(first, b), (self.project, a)])
        for project in (first, self.project):
            report = self.projects.delegation_evidence(self.g, project)
            self.assertIsNone(report["dot_budget"])
            self.assertEqual(report["specialist_audit"]["issue"], "ledger")
            self.assertNotIn("reservation_release", report["advisory"][0])

    def test_admission_rechecks_release_under_writer_lock(self):
        from nexus import project_dot_budget
        self.start_project(dot_tokens=4608)
        task = self.agents.submit_dot("reviewer", self.goal, self.binding())["id"]
        self.assertTrue(self.agents.cancel(task))
        self.assertEqual(self.report()["dot_budget"]["released"], 1)
        original = project_dot_budget._reconcile
        checked = []

        def observe(*args):
            with closing(sqlite3.connect(self.projects.path, timeout=0)) as peer:
                with self.assertRaises(sqlite3.OperationalError) as error:
                    peer.execute("BEGIN IMMEDIATE")
                self.assertEqual(error.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
            checked.append(True)
            return original(*args)

        with patch.object(project_dot_budget, "_reconcile", observe):
            self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id="c"*32))
        self.assertEqual(checked, [True])
        budget = self.report()["dot_budget"]
        self.assertEqual((budget["released"], budget["held"], budget["tokens"]["remaining"]), (1, 1, 0))

    def test_over_cap_diagnostic_keeps_hidden_releases_and_rejects_drift(self):
        from uuid import uuid4
        from nexus.agent_budget import BudgetConflict
        self.start_project(max_attempts=60, dot_tokens=4608)
        tasks = []
        for _ in range(51):
            task = self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id=uuid4().hex))["id"]
            self.assertTrue(self.agents.cancel(task))
            tasks.append(task)
        # Simulate a retained ledger exceeding the plan. The visible detail
        # window cannot account for the oldest release.
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE strategic_metadata SET plan=json_set(plan,'$.max_attempts',50) WHERE project_id=?",
                       (self.project,))
        report = self.report()
        self.assertEqual(report["specialist_audit"]["issue"], "admissions")
        self.assertEqual(report["dot_budget"]["released"], 51)
        self.assertEqual(report["dot_budget"]["required_tokens"], {"reviewer": 4608})
        self.assertEqual(len(report["advisory"]), 50)
        self.assertNotIn(tasks[0], [dot["execution_id"] for dot in report["advisory"]])
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_tasks SET goal='changed' WHERE id=?", (tasks[0],))
        self.assertIsNone(self.report()["dot_budget"])
        with self.assertRaisesRegex(PermissionError, "checkpoint changed"):
            self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id=uuid4().hex))
        state = self.projects.get(self.g, self.project)
        self.ref = state["coordination"]["tasks"][1]["dot_handoff"]["project_ref"]
        with self.assertRaises(BudgetConflict) as denied:
            self.agents.submit_dot("reviewer", self.goal, dict(self.binding(), review_id=uuid4().hex))
        self.assertEqual(denied.exception.reason, "advisory")

    def test_mismatch_never_grants_credit(self):
        from nexus.agent_budget import BudgetConflict
        self.start_project(dot_tokens=4608)
        ident=self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.agents.cancel(ident)
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_tasks SET goal='different' WHERE id=?", (ident,))
        self.assertIsNone(self.report()["dot_budget"])
        self.assertEqual(self.report()["specialist_audit"],dict(issue="ledger",groups=[]))
        with self.assertRaises(BudgetConflict) as denied:
            self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="e"*32))
        self.assertEqual(denied.exception.reason,"dot_ledger")

    def test_controls_and_failure_release_only_before_send(self):
        self.start_project(dot_tokens=9216)
        ident=self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.agents.transition(ident,"queued","running",dot_review=self.binding()["review_id"])
        self.assertTrue(self.agents.transition(ident,"running","failed"))
        self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id="d"*32))
        with closing(self.agents.connect()) as db, db:
            self.agents.controls._set(db,"agent","reviewer",False)
        report=self.report()
        self.assertEqual(report["dot_budget"]["released"],2)
        self.assertEqual(report["dot_budget"]["tokens"]["used"],0)
        self.assertEqual(report["advisory_budget"]["remaining"],0)
        self.assertEqual({d["reservation_release"]["reason"] for d in report["advisory"]},
                         {"failed","interrupted"})

    def test_cancel_after_send_reconciles_measurement_without_release(self):
        from nexus.agent_usage import measure
        self.start_project(dot_tokens=4608)
        ident=self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(ident)
        with measure(self.agents,ident,512) as observe:
            self.assertTrue(self.agents.cancel(ident))
            self.assertEqual(self.report()["dot_budget"]["held"],1)
            observe(120,30)
        report=self.report()
        self.assertEqual(report["dot_budget"]["tokens"]["used"],150)
        self.assertEqual(report["dot_budget"]["released"],0)
        self.assertEqual(report["advisory"][0]["state"],"cancelled")
        self.assertIsNone(report["advisory"][0]["receipt_sha256"])

    def test_failed_dispatch_write_denies_send(self):
        from nexus.agent_budget import BudgetConflict
        from nexus.project_dot_budget import begin_dispatch
        self.start_project(dot_tokens=4608)
        ident=self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.agents.transition(ident,"queued","running",dot_review=self.binding()["review_id"])
        with closing(self.agents.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            with self.assertRaises(BudgetConflict) as error:
                begin_dispatch(self.agents,ident,self.binding())
            self.assertEqual(error.exception.reason,"dot_ledger")
        self.assertTrue(self.agents.transition(ident,"running","failed"))
        self.assertEqual(self.report()["dot_budget"]["released"],1)

    def test_audit_separates_specialists_and_retains_settled_consumption(self):
        from nexus.agent_usage import measure
        from nexus.project_dot_budget import begin_dispatch
        roles=["planner","reviewer","archivist"]
        tasks=[dict(key=role,title=role,acceptance="Checked",depends_on=[],kind="agent",
                    arguments=dict(role=role,goal="Synthetic private scope")) for role in roles]
        project=self.projects.create(self.g,"Synthetic",tasks,dict(dot_tokens=20000,dot_time_seconds=300))["id"]
        self.projects.transition(self.g,project,"approve",True)
        state=self.projects.get(self.g,project)
        for i,task in enumerate(state["coordination"]["tasks"]):
            proposal=task["dot_handoff"]
            agent,goal=proposal["agent"],proposal["goal"]
            receipt=dict(self.receipt(),agent=agent,goal_sha256=sha256(goal.encode()).hexdigest())
            binding=binding_for(self.g,receipt,str(i)*32,project_ref=proposal["project_ref"])
            ident=self.agents.submit_dot(agent,goal,binding)["id"]
            if agent=="planner":
                self.agents.cancel(ident)
                continue
            self.agents.transition(ident,"queued","running",dot_review=binding["review_id"])
            begin_dispatch(self.agents,ident,binding)
            if agent=="reviewer":
                with patch("nexus.agent_usage.monotonic_ns",side_effect=[0,2000000]):
                    with measure(self.agents,ident,512) as observe:
                        observe(8,2)
                self.agents.transition(ident,"running","completed","Private",dot_review=binding["review_id"])
            else:
                self.agents.transition(ident,"running","interrupted")
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM agent_inference_usage")
            db.execute("DELETE FROM agent_execution_events")
        report=self.projects.delegation_evidence(self.g,project)
        audit=report["specialist_audit"]
        self.assertIsNone(audit["issue"])
        groups={r["agent"]:r for r in audit["groups"]}
        self.assertEqual(set(groups),set(roles))
        self.assertEqual(groups["planner"]["released"],1)
        self.assertEqual(groups["planner"]["reserved_tokens"],0)
        self.assertEqual(groups["reviewer"]["tokens"],10)
        self.assertEqual(groups["reviewer"]["wall_us"],2000)
        self.assertEqual(groups["archivist"]["interrupted"],1)
        self.assertEqual(groups["archivist"]["retained"],1)
        self.assertEqual(groups["archivist"]["reserved_tokens"],4608)
        self.assertEqual(groups["archivist"]["reserved_us"],120000000)
        self.assertTrue(all(row["trace_gaps"]==1 for row in groups.values()))
        self.assertEqual(self.report()["specialist_audit"]["groups"],[])
        self.assertNotIn("Private",json.dumps(audit))
        self.assertNotIn(ident,json.dumps(audit))
        self.assertFalse(report["authorization_to_execute"])

    def test_audit_covers_more_than_display_window_and_is_read_only(self):
        from uuid import uuid4
        from nexus.project_evidence import capture, evidence
        self.start_project(dot_tokens=4608,max_attempts=60)
        for _ in range(60):
            ident=self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id=uuid4().hex))["id"]
            self.assertTrue(self.agents.cancel(ident))
        with closing(self.agents.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            state=self.projects.detail(db,self.project)
            before=tuple(db.iterdump())
            result=evidence(capture(db,state))
            self.assertEqual(tuple(db.iterdump()),before)
        self.assertEqual(len(result["advisory"]),50)
        self.assertTrue(result["window_limited"])
        group,=result["specialist_audit"]["groups"]
        self.assertEqual((group["admitted"],group["released"],group["cancelled"]),(60,60,60))
        self.assertEqual(group["reserved_tokens"],0)
        self.assertEqual(self.report()["specialist_audit"],result["specialist_audit"])

    def test_uncapped_audit_never_invents_missing_usage(self):
        from nexus.agent_usage import measure
        ident=self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(ident)
        with measure(self.agents,ident,512) as observe:
            observe(0,0)
        self.agents.transition(ident,"running","failed")
        group,=self.report()["specialist_audit"]["groups"]
        self.assertEqual((group["failed"],group["measured"],group["tokens"]),(1,1,0))
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM agent_inference_usage")
        group,=self.report()["specialist_audit"]["groups"]
        self.assertEqual((group["measured"],group["unmeasured"],group["held"]),(0,1,0))

    def test_audit_refuses_inconsistent_usage_without_changing_receipts(self):
        from nexus.agent_usage import measure
        self.start_project(dot_time_seconds=5,dot_tokens=4608)
        ident=self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(ident)
        with measure(self.agents,ident,512) as observe:
            observe(18,2)
        self.agents.transition(ident,"running","completed","Private",dot_review=self.binding()["review_id"])
        before=self.report()
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_inference_usage SET output_tokens=3")
        after=self.report()
        self.assertEqual(after["specialist_audit"],dict(issue="usage",groups=[]))
        self.assertEqual(after["dot_budget"],before["dot_budget"])
        self.assertEqual(after["advisory"][0]["receipt_sha256"],before["advisory"][0]["receipt_sha256"])
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_inference_usage SET output_tokens=2")
            db.execute("INSERT INTO agent_inference_usage VALUES(NULL,?,500,0,0)",(ident,))
        self.assertEqual(self.report()["specialist_audit"]["issue"],"usage")

    def test_audit_refuses_inconsistent_identity_even_outside_history(self):
        self.start_project(dot_tokens=4608)
        ident=self.agents.submit_dot("reviewer",self.goal,self.binding())["id"]
        self.begin_call(ident)
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM agent_execution_events")
            db.execute("UPDATE agent_dot_bindings SET intent=json_set(intent,'$.model_revision',99)")
        self.assertEqual(self.report()["specialist_audit"],dict(issue="binding",groups=[]))

    def test_indexed_details_keep_global_boundaries_and_rowid_gaps(self):
        ident = self.delegated()
        original = self.report()["advisory"][0]["receipt_sha256"]
        with closing(self.agents.connect()) as db, db:
            db.executemany("""INSERT INTO agent_dot_bindings(rowid,task_id,review_id,intent)
                               VALUES(?,?,?,?)""",
                           [(i*3, f"other{i}", str(i), '{"review_id":"other"}')
                            for i in range(1, 2000)])
        report = self.report()
        self.assertFalse(report["window_limited"])
        self.assertEqual(report["advisory"][0]["receipt_sha256"], original)
        with closing(self.agents.connect()) as db, db:
            db.execute("""INSERT INTO agent_dot_bindings VALUES('extra','extra','{"review_id":"extra"}')""")
        report = self.report()
        self.assertTrue(report["window_limited"])
        self.assertEqual(report["advisory"], [])
        self.assertEqual(report["specialist_audit"]["groups"][0]["completed"],1)
        with closing(self.agents.connect()) as db, db:
            db.execute("DELETE FROM agent_dot_bindings WHERE task_id='extra'")
        self.assertEqual(self.report()["advisory"][0]["execution_id"],ident)
        self.assertEqual(self.report()["advisory"][0]["receipt_sha256"],original)

    def test_old_unknown_binding_blocks_even_outside_detail_window(self):
        from nexus.agent_budget import BudgetConflict
        with closing(self.agents.connect()) as db, db:
            db.execute("INSERT INTO agent_dot_bindings VALUES('bad','bad','{')")
            db.executemany("""INSERT INTO agent_dot_bindings VALUES(?,?,'{"review_id":"ordinary"}')""",
                           [(f"other{i}",str(i)) for i in range(2000)])
        with self.assertRaises(BudgetConflict):
            self.agents.submit_dot("reviewer", self.goal, self.binding())
        self.assertIsNone(self.report()["advisory_budget"])
        with closing(self.agents.connect()) as db, db:
            db.execute("""UPDATE agent_dot_bindings SET intent='{"review_id":"fixed"}' WHERE task_id='bad'""")
        self.assertEqual(self.report()["advisory_budget"]["used"],0)
        self.delegated()
        with closing(self.agents.connect()) as db, db:
            db.execute("UPDATE agent_dot_bindings SET intent='{}' WHERE task_id='bad'")
        report=self.report()
        self.assertIsNone(report["advisory_budget"])
        self.assertEqual(report["specialist_audit"]["issue"],"admissions")
        self.assertEqual(len(report["advisory"]),1)
        self.assertIsNotNone(report["advisory"][0]["receipt_sha256"])

    def test_event_window_is_global_even_with_unpruned_history(self):
        self.delegated()
        with closing(self.agents.connect()) as db, db:
            db.executemany("""INSERT INTO agent_execution_events VALUES(?, 'another', 'reviewer',
                               'queued', '2027-01-01T00:00:00+00:00')""",[(4*i,) for i in range(1,1999)])
        report = self.report()
        dot, = report["advisory"]
        self.assertEqual([e["state"] for e in dot["events"]],["running","completed"])
        self.assertIsNone(dot["receipt_sha256"])
        self.assertEqual(report["specialist_audit"]["groups"][0]["trace_gaps"],1)

    def test_rollup_reuses_verified_rows_and_indexed_lookup(self):
        from nexus import project_evidence
        from uuid import uuid4
        self.start_project(max_attempts=60)
        for i in range(52):
            task=self.agents.submit_dot("reviewer",self.goal,dict(self.binding(),review_id=uuid4().hex))
            self.agents.cancel(task["id"])
        with closing(self.agents.connect()) as db:
            plan = db.execute("EXPLAIN QUERY PLAN "+project_evidence._PROJECT_ROWS,(self.project,))
            self.assertTrue(any("SEARCH" in r[-1] and "dot_owner_idx" in r[-1] for r in plan))
        with patch.object(project_evidence,"advisory",wraps=project_evidence.advisory) as verify:
            report=self.report()
        self.assertEqual(verify.call_count,52)
        self.assertEqual(len(report["advisory"]),50)
        self.assertEqual(report["specialist_audit"]["groups"][0]["admitted"],52)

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
        await self.exercise_dispatch(timeout=False)

    async def test_project_deadline_interrupts_provider_and_blocks_next_preview(self):
        await self.exercise_dispatch(timeout=True)

    async def exercise_dispatch(self, timeout):
        import asyncio
        import httpx
        from fastapi import FastAPI
        from nexus.agents_api import router
        fixture = ProjectDotTests()
        fixture.setUp()
        fixture.start_project(dot_time_seconds=1 if timeout else 30, dot_tokens=4661)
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

        async def handler(request):
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "local:test")
            self.assertEqual(payload["tools"], [])
            calls.append(payload)
            if timeout:
                await asyncio.sleep(3)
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
                blocked = ProjectDotTests()
                blocked.agents, blocked.projects, blocked.g = agents, projects, g
                blocked.start_project(dot_tokens=4607)
                refused = await client.post(path+"preview",json={
                    **body,"goal":blocked.goal,"project_ref":blocked.ref})
                self.assertEqual(refused.status_code,409)
                self.assertEqual(provider.installed.await_count,0)
                self.assertEqual(len(g.audit(decision="deny",action="agents.budget.preview.dot_tokens")),1)
                self.assertEqual(blocked.report()["dot_budget"]["held"],0)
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
                if timeout:
                    self.assertEqual(done.status_code,503,done.text)
                    self.assertEqual(len(calls),1)
                    self.assertEqual(agents.list()[0]["state"],"failed")
                    self.assertEqual(len(g.audit(decision="deny",action="agents.budget.dot.timeout")),1)
                    report = fixture.report()
                    self.assertIsNone(report["advisory"][0]["receipt_sha256"])
                    self.assertEqual(report["dot_budget"]["partial"],1)
                    self.assertEqual(report["dot_budget"]["tokens"]["used"],4608)
                    self.assertEqual((await client.post(path+"preview",json=body)).status_code,409)
                    self.assertEqual(len(calls),1)
                    return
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
                audit = evidence.json()["specialist_audit"]
                self.assertIsNone(audit["issue"])
                group, = audit["groups"]
                self.assertEqual((group["measured"],group["partial"],group["failed"]),(1,1,1))
                self.assertEqual((group["tokens"],group["reserved_tokens"]),(53,4608))
                ledger = evidence.json()["dot_budget"]
                self.assertEqual(ledger["released"],0)
                self.assertEqual(ledger["required_tokens"],{"reviewer":4608})
                self.assertEqual(ledger["tokens"],dict(limit=4661,used=4661,remaining=0,warning=True))
                self.assertEqual((ledger["held"],ledger["partial"]),(0,1))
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
                self.assertEqual(ledger["wall_us"]["used"], totals["wall_us"])
                self.assertEqual(group["wall_us"],totals["wall_us"])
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


def test_schema_23_preserves_measurements_and_rolls_back_bad_ledger(tmp_path):
    from nexus.schema import initialize_schema, check_schema, SCHEMA_VERSION
    import pytest
    for broken in (False, True):
        path = tmp_path / f"upgrade-{broken}.db"
        initialize_schema(path)
        task = AgentTasks(path).submit("reviewer","Synthetic")["id"]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("INSERT INTO agent_inference_usage VALUES(NULL,?,42,10,5)",(task,))
            db.execute("DROP TRIGGER project_dot_release")
            db.execute("DROP TABLE project_dot_dispatch")
            db.execute("DROP TABLE project_dot_reservations")
            db.execute("UPDATE schema_version SET version=23")
            if broken:
                db.execute("CREATE TABLE project_dot_reservations (bad TEXT)")
        if broken:
            with pytest.raises(ValueError,match="project_dot_reservations"):
                initialize_schema(path)
        else:
            initialize_schema(path)
            check_schema(path)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT version FROM schema_version").fetchone()[0] == (23 if broken else SCHEMA_VERSION)
            assert db.execute("SELECT * FROM project_dot_reservations").fetchall() == []
            assert db.execute("SELECT task_id,wall_us,input_tokens,output_tokens FROM agent_inference_usage").fetchall() == [(task,42,10,5)]


def test_schema_24_keeps_legacy_holds_without_no_send_proof(tmp_path):
    import pytest
    from nexus.schema import initialize_schema,check_schema,SCHEMA_VERSION
    for broken in (True,False):
        path=tmp_path/f"dispatch-{broken}.db"
        initialize_schema(path)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TRIGGER project_dot_release")
            db.execute("DROP TABLE project_dot_dispatch")
            db.execute("UPDATE schema_version SET version=24")
            db.execute("INSERT INTO project_dot_reservations VALUES('legacy','project',5000000,4608,'held')")
            if broken:
                db.execute("CREATE TABLE project_dot_dispatch(bad TEXT)")
        if broken:
            with pytest.raises(ValueError,match="project_dot_dispatch"):
                initialize_schema(path)
        else:
            initialize_schema(path)
            check_schema(path)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT version FROM schema_version").fetchone()[0]==(24 if broken else SCHEMA_VERSION)
            assert db.execute("SELECT * FROM project_dot_dispatch").fetchall()==[]
            assert db.execute("SELECT * FROM project_dot_reservations").fetchall()==[("legacy","project",5000000,4608,"held")]
