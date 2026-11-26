import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents import executor


class ExecutorTaskRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "nexus.db"
        self.db_patcher = patch.object(executor, "DB_PATH", self.db_path)
        self.db_patcher.start()

        with sqlite3.connect(self.db_path) as db:
            db.executescript("""
                CREATE TABLE plans (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL
                );

                CREATE TABLE tasks (
                    id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    recommended_tool TEXT,
                    tool_recommendation_reason TEXT,
                    tool_recommendation_score REAL,
                    tool_recommendation_samples INTEGER
                );

                CREATE TABLE execution_actions (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    arguments TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                INSERT INTO plans (id, status)
                VALUES ('plan-1', 'active');

                INSERT INTO tasks (
                    id, plan_id, position, title, description,
                    priority, status, recommended_tool,
                    tool_recommendation_reason,
                    tool_recommendation_score,
                    tool_recommendation_samples
                )
                VALUES (
                    'task-1', 'plan-1', 1, 'Ler arquivo',
                    'Analisar o conteúdo do arquivo', 'normal',
                    'pending', 'read_file',
                    'Ler ou analisar o conteúdo de um arquivo.',
                    92.5, 4
                );
            """)

    def tearDown(self):
        self.db_patcher.stop()
        self.temp_dir.cleanup()

    def test_task_proposal_uses_recommended_tool_when_omitted(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                UPDATE tasks
                SET status = 'in_progress'
                WHERE id = 'task-1'
            """)

        with patch.object(executor, "resolve_safe_path"):
            response = executor.propose_task_action(
                "task-1",
                executor.TaskActionProposal(
                    arguments={"area": "vault", "path": "."}
                )
            )

        with sqlite3.connect(self.db_path) as db:
            action = db.execute(
                "SELECT tool, status FROM execution_actions WHERE id = ?",
                (response["action_id"],)
            ).fetchone()

        self.assertEqual(action[0], "read_file")
        self.assertEqual(action[1], "pending_approval")

    def test_task_proposal_allows_explicit_tool_override(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                UPDATE tasks
                SET status = 'in_progress'
                WHERE id = 'task-1'
            """)

        with patch.object(executor, "resolve_safe_path"):
            response = executor.propose_task_action(
                "task-1",
                executor.TaskActionProposal(
                    tool="list_directory",
                    arguments={"area": "vault", "path": "."}
                )
            )

        with sqlite3.connect(self.db_path) as db:
            action = db.execute(
                "SELECT tool FROM execution_actions WHERE id = ?",
                (response["action_id"],)
            ).fetchone()

        self.assertEqual(action[0], "list_directory")

    def test_task_without_recommendation_requires_manual_tool(self):
        from fastapi import HTTPException

        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                UPDATE tasks
                SET status = 'in_progress', recommended_tool = NULL
                WHERE id = 'task-1'
            """)

        with self.assertRaises(HTTPException) as context:
            executor.propose_task_action(
                "task-1",
                executor.TaskActionProposal(
                    arguments={"area": "vault", "path": "."}
                )
            )

        self.assertEqual(context.exception.status_code, 409)

    def test_executable_tasks_include_planner_recommendation(self):
        tasks = executor.list_executable_tasks()

        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["recommended_tool"], "read_file")
        self.assertEqual(
            tasks[0]["tool_recommendation_reason"],
            "Ler ou analisar o conteúdo de um arquivo."
        )
        self.assertEqual(tasks[0]["tool_recommendation_score"], 92.5)
        self.assertEqual(tasks[0]["tool_recommendation_samples"], 4)


if __name__ == "__main__":
    unittest.main()
