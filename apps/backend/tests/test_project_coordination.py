"""Local coordination snapshots use real SQLite and RuntimeGuardian."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus.agents import AgentTasks
from nexus.guardian import RuntimeGuardian, Policy
from nexus.projects import ProjectStore


def task(key, deps=(), role=None):
    return {"key": key, "title": key, "acceptance": "Reviewed", "depends_on": list(deps),
            "kind": "agent" if role else "manual",
            "arguments": {"role": role, "goal": "Review fixture"} if role else {}}


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        path = Path(self.root.name) / "nexus.db"
        sqlite3.connect(path).close()
        security = Path(self.root.name) / "guardian.db"
        sqlite3.connect(security).close()
        self.guard = RuntimeGuardian(security, Policy(frozenset({
            "projects.read", "projects.propose", "projects.review", "projects.control",
            "projects.run", "agents.run", "agents.read", "guardian.stop", "guardian.resume",
        })))
        self.store = ProjectStore(path)
        self.agents = AgentTasks(path)

    def create(self, tasks, budget=60):
        return self.store.create(self.guard, "Fixture", tasks, {"max_attempts": budget})["id"]

    def read(self, project):
        return self.store.get(self.guard, project)

    def approve(self, project):
        self.store.transition(self.guard, project, "approve", True)

    def run_batch(self, project, keys, snapshot):
        with patch("nexus.resources.snapshot", return_value={"ram": {"available": 4 * 1024**3}}):
            return self.store.batch(self.guard, None, self.agents, project, keys, True,
                                    lambda _: None, snapshot)

    def test_batch_budget_manual_and_dependencies(self):
        project = self.create([task("a", role="planner"), task("b", role="reviewer"),
                               task("c", role="archivist"), task("d"), task("e", ["d"])], 2)
        draft = self.read(project)["coordination"]
        self.assertEqual(draft["suggested_batch"], [])
        self.approve(project)
        state = self.read(project)
        view = state["coordination"]
        self.assertEqual(view["suggested_batch"], ["a", "b"])
        self.assertFalse(view["authorization_to_execute"])
        self.assertEqual(view["state_sha256"], state["recovery"]["state_sha256"])
        rows = {item["key"]: item for item in view["tasks"]}
        self.assertEqual(rows["d"]["decision"], "manual_review")
        self.assertEqual(rows["e"]["missing_dependencies"], ["d"])
        self.assertEqual(state["attempts_used"], 0)

    def test_batch_checks_largest_ram_floor_before_first_claim(self):
        project = self.create([task("a", role="planner"), task("b", role="reviewer")], 2)
        self.approve(project)
        profile = self.agents.controls.profile("reviewer")["profile"]
        self.agents.controls.configure("reviewer", dict(profile, minimum_available_ram_mib=2048), 0)
        with patch("nexus.resources.snapshot", return_value={"effective_ram":{"available":1024**3}}):
            with self.assertRaises(PermissionError):
                self.store.batch(self.guard, None, self.agents, project, ["a","b"], True, lambda _:None)
        self.assertEqual(self.read(project)["attempts_used"], 0)
        self.assertEqual(len(self.guard.audit(decision="deny",action="agents.budget.batch.ram")),1)
        # Sequential minima are not simultaneous allocations.
        with patch("nexus.resources.snapshot", return_value={"effective_ram":{"available":2*1024**3}}):
            result = self.store.batch(self.guard, None, self.agents, project, ["a","b"], True, lambda _:None)
        self.assertEqual(result["attempts_used"], 2)

    def test_priorities_consider_paths_and_unblocks_before_batch_limit(self):
        tasks = [task(k, role="planner") for k in ("a", "b", "c", "d", "x", "y", "z")]
        tasks += [task("follow", ["y"]), task("another", ["y"]), task("mixed", ["a","b"]),
                  task("middle", ["z"]), task("release", ["middle"])]
        project = self.store.create(self.guard, "Plan", tasks, {
            "milestones":["release", "x"], "max_attempts":3})["id"]
        self.approve(project)
        state = self.read(project)
        self.assertEqual(state["coordination"]["suggested_batch"], ["x","z","y"])
        self.assertFalse(state["coordination"]["authorization_to_execute"])
        self.assertEqual(state["attempts_used"], 0)
        # The user's explicit, valid selection still wins.
        result = self.run_batch(project, ["a"], state["coordination"]["state_sha256"])
        self.assertEqual(result["attempts_used"], 1)
        self.assertEqual(result["coordination"]["suggested_batch"], ["x","z"])

    def test_stale_snapshot_refused_without_claim(self):
        project = self.create([task("manual"), task("review", role="reviewer")])
        self.approve(project)
        prior = self.read(project)["coordination"]["state_sha256"]
        self.store.finish(self.guard, project, "manual", "Checked", True)
        with self.assertRaises(ValueError):
            self.run_batch(project, ["review"], prior)
        self.assertEqual(self.read(project)["attempts_used"], 0)
        fresh = self.read(project)["coordination"]["state_sha256"]
        result = self.run_batch(project, ["review"], fresh)
        self.assertEqual(result["attempts_used"], 1)
        self.assertEqual(result["coordination"]["tasks"][1]["decision"], "review_result")

    def test_handoff_requires_human_accepted_dependency(self):
        project = self.create([task("plan", role="planner"), task("review", ["plan"], "reviewer")])
        self.approve(project)
        snapshot = self.read(project)["coordination"]["state_sha256"]
        view = self.run_batch(project, ["plan"], snapshot)["coordination"]
        self.assertEqual(view["suggested_batch"], [])
        self.assertEqual(view["tasks"][1]["accepted_sources"], [])
        self.store.finish(self.guard, project, "plan", "Reviewed", True)
        state = self.read(project)
        view = state["coordination"]
        self.assertEqual(view["suggested_batch"], ["review"])
        self.assertEqual(view["tasks"][1]["accepted_sources"], [{"task_key": "plan", "agent": "planner"}])
        self.agents.controls.set("agent", "reviewer", False)
        with self.assertRaises(PermissionError):
            self.run_batch(project, ["review"], view["state_sha256"])
        self.assertEqual(self.read(project)["attempts_used"], 1)
        self.agents.controls.set("agent", "reviewer", True)
        result = self.run_batch(project, ["review"], self.read(project)["coordination"]["state_sha256"])
        self.assertEqual(result["tasks"][1]["result"]["accepted_inputs"][0]["agent"], "planner")

    def test_stop_pause_and_global_busy(self):
        project = self.create([task("review", role="reviewer")])
        self.approve(project)
        other = self.create([task("other", role="planner")])
        self.approve(other)
        with sqlite3.connect(self.store.path) as db:
            db.execute("UPDATE strategic_tasks SET state='running', claim='fixture' WHERE project_id=?", (other,))
        view = self.read(project)["coordination"]
        self.assertTrue(view["executor_busy"])
        self.assertEqual(view["suggested_batch"], [])
        self.assertEqual(view["tasks"][0]["decision"], "executor_busy")
        self.store.transition(self.guard, project, "pause", True)
        self.assertEqual(self.read(project)["coordination"]["tasks"][0]["decision"], "project_inactive")
        self.guard.set_stopped(True)
        with self.assertRaises(PermissionError):
            self.read(project)

    def handoff_project(self, third=False):
        tasks = [task("plan", role="planner"), task("review", ["plan"], "reviewer")]
        if third:
            tasks.append(task("archive", ["review"], "archivist"))
        project = self.create(tasks)
        self.approve(project)
        self.run_batch(project, ["plan"], self.read(project)["coordination"]["state_sha256"])
        self.store.finish(self.guard, project, "plan", "Reviewed source", True)
        self.run_batch(project, ["review"], self.read(project)["coordination"]["state_sha256"])
        return project

    def edit_result(self, project, key, edit):
        with sqlite3.connect(self.store.path) as db:
            raw = db.execute("SELECT result FROM strategic_tasks WHERE project_id=? AND key=?",
                             (project, key)).fetchone()[0]
            result = json.loads(raw)
            edit(result)
            db.execute("UPDATE strategic_tasks SET result=? WHERE project_id=? AND key=?",
                       (json.dumps(result), project, key))

    def test_digest_detects_change_outside_excerpt_and_prevents_acceptance(self):
        project = self.handoff_project()
        state = self.read(project)
        result = state["tasks"][1]["result"]
        self.assertRegex(result["handoff_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(state["coordination"]["tasks"][1]["handoff_integrity"], "digest_match")
        self.assertEqual(len(self.store.collaborations(self.guard)), 1)
        # Keep the exact excerpt, change the accepted note.
        self.edit_result(project, "plan", lambda row: row.update(acceptance_note="Changed note"))
        self.assertEqual(self.store.collaborations(self.guard), [])
        self.assertEqual(self.read(project)["coordination"]["tasks"][1]["decision"], "invalid_handoff")
        with self.assertRaises(ValueError):
            self.store.finish(self.guard, project, "review", "Reviewed", True)
        self.assertEqual(self.read(project)["tasks"][1]["state"], "awaiting_review")

    def test_legacy_exact_inputs_and_forgery(self):
        project = self.handoff_project()
        # Simulate a result recorded before the digest was introduced.
        self.edit_result(project, "review", lambda result: result.pop("handoff_sha256"))
        self.assertEqual(self.read(project)["coordination"]["tasks"][1]["handoff_integrity"], "legacy_match")
        self.assertEqual(len(self.store.collaborations(self.guard)), 1)
        self.edit_result(project, "review", lambda result: result["accepted_inputs"][0].update(excerpt="Forged"))
        self.assertEqual(self.store.collaborations(self.guard), [])
        with self.assertRaises(ValueError):
            self.store.finish(self.guard, project, "review", "Reviewed", True)

    def test_corrupt_transitive_source_blocks_new_attempt(self):
        project = self.handoff_project(third=True)
        self.store.finish(self.guard, project, "review", "Accepted", True)
        self.edit_result(project, "plan", lambda row: row.update(acceptance_note="Changed"))
        state = self.read(project)
        self.assertEqual(state["coordination"]["tasks"][0]["decision"], "invalid_handoff")
        self.assertEqual(state["coordination"]["suggested_batch"], [])
        with self.assertRaises(ValueError):
            self.run_batch(project, ["archive"], state["coordination"]["state_sha256"])
        self.assertEqual(self.read(project)["attempts_used"], 2)

    def test_guardian_revocation_during_history_read(self):
        self.handoff_project()
        verify = self.store.verified_handoff

        def revoke(*args):
            value = verify(*args)
            self.guard.set_stopped(True)
            self.guard.set_stopped(False)
            return value

        with patch.object(self.store, "verified_handoff", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.store.collaborations(self.guard)

    def test_guardian_revocation_during_result_publication_rolls_back(self):
        project = self.create([task("plan", role="planner")])
        self.approve(project)
        before = self.read(project)["coordination"]["state_sha256"]
        detail = self.store.detail

        def revoke(db, key):
            value = detail(db, key)
            if value["tasks"][0]["state"] == "awaiting_review":
                self.guard.set_stopped(True)
                self.guard.set_stopped(False)
            return value

        with patch.object(self.store, "detail", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.run_batch(project, ["plan"], before)
        state = self.read(project)
        self.assertEqual(state["tasks"][0]["state"], "failed")
        self.assertIsNone(state["tasks"][0]["result"])
        self.assertNotIn("result_ready", [e["action"] for e in self.store.audit(self.guard, project)])


    def test_receipt_survives_acceptance_and_restart_but_not_project_replay(self):
        project = self.handoff_project()
        result = self.read(project)["tasks"][1]["result"]
        self.store.finish(self.guard, project, "review", "Accepted", True)
        reopened = ProjectStore(self.store.path)
        state = reopened.get(self.guard, project)
        self.assertEqual(state["coordination"]["tasks"][1]["handoff_integrity"], "digest_match")
        with self.assertRaises(ValueError):
            reopened.verified_handoff("different-project", state["tasks"][1], state["tasks"], result)

    def test_guardian_revocation_during_acceptance_rolls_back(self):
        project = self.create([task("manual")])
        self.approve(project)
        detail = self.store.detail

        def revoke(db, key):
            value = detail(db, key)
            if value["state"] == "completed":
                self.guard.set_stopped(True)
                self.guard.set_stopped(False)
            return value

        with patch.object(self.store, "detail", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.store.finish(self.guard, project, "manual", "Accepted", True)
        self.assertEqual(self.read(project)["tasks"][0]["state"], "pending")
        self.assertNotIn("accepted", [e["action"] for e in self.store.audit(self.guard, project)])

    def test_formal_receipt_survives_acceptance_and_rejects_source_drift(self):
        project = self.handoff_project()
        def review():
            return self.store.delegation_evidence(self.guard, project)["formal"][1]
        row = review()
        self.assertEqual(row["integrity"], "digest_match")
        self.assertEqual(row["sources"], ["plan"])
        self.assertTrue(row["claims_match_attempts"])
        self.assertEqual([e["action"] for e in row["events"]], ["claimed", "agent_handoff", "result_ready"])
        self.store.finish(self.guard, project, "review", "Private note", True)
        self.assertEqual(review()["receipt_sha256"], row["receipt_sha256"])
        self.edit_result(project, "plan", lambda item: item.update(acceptance_note="Changed"))
        self.assertEqual(review()["integrity"], "invalid")
        self.assertIsNone(review()["receipt_sha256"])

    def test_formal_validation_releases_reader_and_observes_drift_on_next_read(self):
        from contextlib import closing
        from nexus import project_evidence
        project = self.handoff_project()
        before = self.store.delegation_evidence(self.guard, project)
        original = project_evidence.formal

        def change_source(state, task):
            if task["key"] == "review":
                with closing(sqlite3.connect(self.store.path, timeout=0)) as writer, writer:
                    writer.execute("BEGIN EXCLUSIVE")
                    writer.execute("""UPDATE strategic_tasks SET result=json_set(result,'$.acceptance_note','Drift')
                                      WHERE project_id=? AND key='plan'""", (project,))
            return original(state, task)

        with patch.object(project_evidence, "formal", change_source):
            self.assertEqual(self.store.delegation_evidence(self.guard, project), before)
        self.assertIsNotNone(before["formal"][1]["receipt_sha256"])
        fresh = self.store.delegation_evidence(self.guard, project)
        self.assertEqual(fresh["formal"][1]["integrity"], "invalid")
        self.assertIsNone(fresh["formal"][1]["receipt_sha256"])

    def test_revocation_blocks_delegation_report(self):
        project = self.handoff_project()
        from nexus.project_evidence import evidence
        def revoke(*args):
            report = evidence(*args)
            self.guard.set_stopped(True)
            self.guard.set_stopped(False)
            return report
        with patch("nexus.project_evidence.evidence", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.store.delegation_evidence(self.guard, project)

    def archive_fixture(self):
        project = self.create([task("plan", role="planner"), task("review", ["plan"], "reviewer"),
                               task("archive", ["review"], "archivist"), task("extra", role="planner")])
        self.approve(project)
        for key in ("plan", "review"):
            self.run_batch(project, [key], self.read(project)["coordination"]["state_sha256"])
            self.store.finish(self.guard, project, key, "Reviewed", True)
        return project

    def fail_archive(self, project):
        with patch.object(self.agents, "advisory", side_effect=RuntimeError("fixture failure")):
            with self.assertRaisesRegex(RuntimeError, "fixture failure"):
                self.run_batch(project, ["archive"], self.read(project)["coordination"]["state_sha256"])
        return self.read(project)["recovery"]["retry"]["archive"]

    def test_invalid_second_handoff_denied_before_first_claim(self):
        project = self.archive_fixture()
        self.edit_result(project, "plan", lambda r: r.update(acceptance_note="Changed source"))
        before = self.read(project)
        with self.assertRaises(ValueError):
            self.run_batch(project, ["extra", "archive"], before["coordination"]["state_sha256"])
        self.assertEqual(self.read(project)["attempts_used"], before["attempts_used"])
        self.assertFalse(any(e["task_key"] == "extra" for e in self.store.audit(self.guard, project)))

    def test_failed_task_cannot_requeue_with_invalid_source_chain(self):
        project = self.archive_fixture()
        receipt = self.fail_archive(project)
        self.edit_result(project, "plan", lambda r: r.update(acceptance_note="Changed source"))
        for paused in (False, True):
            if paused:
                self.store.transition(self.guard, project, "pause", True)
            state = self.read(project)
            self.assertNotIn("archive", state["recovery"]["retry"])
            self.assertEqual(state["coordination"]["tasks"][0]["handoff_integrity"], "invalid")
            with self.assertRaises(ValueError):
                self.store.reconcile(self.guard, project, "archive", True, receipt, agents=self.agents)
            self.assertEqual(self.read(project)["tasks"][0]["state"], "failed")

    def test_retry_recovery_to_accepted_receipt_across_restart(self):
        project = self.archive_fixture()
        old = self.fail_archive(project)
        self.guard.set_stopped(True)
        self.guard.set_stopped(False)
        with self.assertRaises(ValueError):
            self.store.reconcile(self.guard, project, "archive", True, old, agents=self.agents)
        fresh = self.read(project)["recovery"]["retry"]["archive"]
        self.store.reconcile(self.guard, project, "archive", True, fresh, agents=self.agents)
        self.assertEqual(self.read(project)["attempts_used"], 3)
        self.assertEqual(self.read(project)["tasks"][0]["state"], "pending")
        with self.assertRaises(ValueError):
            self.store.reconcile(self.guard, project, "archive", True, fresh, agents=self.agents)
        self.run_batch(project, ["archive"], self.read(project)["coordination"]["state_sha256"])
        report = self.store.delegation_evidence(self.guard, project)["formal"][0]
        self.assertEqual(report["state"], "awaiting_review")
        self.assertEqual(report["integrity"], "digest_match")
        self.assertEqual(report["attempts"], 2)
        self.assertEqual([e["action"] for e in report["events"]],
                         ["claimed", "failed", "retry_authorized", "claimed", "agent_handoff", "result_ready"])
        self.store.finish(self.guard, project, "archive", "Accepted", True)
        reopened = ProjectStore(self.store.path)
        final = reopened.delegation_evidence(self.guard, project)["formal"][0]
        self.assertEqual(final["state"], "completed")
        self.assertEqual(final["receipt_sha256"], report["receipt_sha256"])
        self.assertEqual(final["events"][-1]["action"], "accepted")
        self.assertEqual(self.agents.list(), [])


if __name__ == "__main__":
    unittest.main()
