import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import developer_engine as developer


class DeveloperProposalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.backend = self.root / "app" / "backend"
        self.frontend = self.root / "app" / "frontend" / "src"
        self.backend.mkdir(parents=True)
        self.frontend.mkdir(parents=True)
        self.target = self.backend / "sample.py"
        self.target.write_text("value = 1\n", encoding="utf-8")
        self.db = self.root / "nexus.db"
        self.root_patch = patch.object(developer, "ROOT", self.root)
        self.roots_patch = patch.object(developer, "ALLOWED_ROOTS", (self.backend, self.frontend))
        self.db_patch = patch.object(developer, "DB_PATH", self.db)
        self.root_patch.start()
        self.roots_patch.start()
        self.db_patch.start()
        developer.init_developer()

    def tearDown(self):
        self.db_patch.stop()
        self.roots_patch.stop()
        self.root_patch.stop()
        self.temp.cleanup()

    def proposal(self):
        return developer.create_proposal(
            "Otimizar amostra", "Reduzir trabalho redundante", "Menos operações",
            "Afeta um módulo", "Risco baixo", ["python -m unittest"],
            [{"file_path": "app/backend/sample.py", "explanation": "Atualiza valor",
              "proposed_content": "value = 2\n"}],
        )

    def test_change_requires_explicit_approval(self):
        proposal = self.proposal()
        self.assertEqual(self.target.read_text(encoding="utf-8"), "value = 1\n")
        change_id = proposal["changes"][0]["id"]
        reviewed = developer.review_change(proposal["id"], change_id, "approve")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "value = 2\n")
        self.assertEqual(reviewed["changes"][0]["status"], "applied")
        self.assertEqual(reviewed["status"], "completed")

    def test_rejection_does_not_modify_file(self):
        proposal = self.proposal()
        reviewed = developer.review_change(proposal["id"], proposal["changes"][0]["id"], "reject")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "value = 1\n")
        self.assertEqual(reviewed["status"], "rejected")

    def test_stale_file_is_not_overwritten(self):
        proposal = self.proposal()
        self.target.write_text("value = 3\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            developer.review_change(proposal["id"], proposal["changes"][0]["id"], "approve")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "value = 3\n")

    def test_outside_paths_are_rejected(self):
        with self.assertRaises(ValueError):
            developer.create_proposal(
                "Invalid", "Reason", "Benefit", "Impact", "Risk", [],
                [{"file_path": "data/private.txt", "explanation": "x", "proposed_content": "y"}],
            )


if __name__ == "__main__":
    unittest.main()
