import tempfile
import unittest
from pathlib import Path
import workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        workspace.DB_PATH = Path(self.temp.name) / "test.db"
        workspace.init_workspace()

    def tearDown(self):
        self.temp.cleanup()

    def test_project_page_and_search(self):
        project = workspace.create_project("NEXUS 2", "Roadmap", priority=1)
        page = workspace.create_page("Arquitetura", "Memória compartilhada", project["id"], ["design"])
        self.assertEqual(workspace.get_page(page["id"])["project_id"], project["id"])
        result = workspace.search_workspace("compartilhada")
        self.assertEqual(len(result["pages"]), 1)
        self.assertEqual(workspace.list_projects()[0]["id"], project["id"])

    def test_page_rejects_unknown_project(self):
        with self.assertRaises(ValueError):
            workspace.create_page("Página", "Conteúdo", "missing")


if __name__ == "__main__":
    unittest.main()
