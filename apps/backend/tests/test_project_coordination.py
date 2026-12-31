"""Local coordination snapshots use real SQLite and RuntimeGuardian."""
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
        self.guard = RuntimeGuardian(path, Policy(frozenset({
            "projects.read", "projects.propose", "projects.review", "projects.control",
            "projects.run", "agents.run", "guardian.stop", "guardian.resume",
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


if __name__ == "__main__":
    unittest.main()
