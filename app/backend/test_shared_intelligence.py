import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import shared_intelligence as intelligence


class SharedIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "nexus.db"
        self.db_patcher = patch.object(intelligence, "DB_PATH", self.db_path)
        self.db_patcher.start()
        intelligence.init_shared_intelligence()

    def tearDown(self):
        self.db_patcher.stop()
        self.temp_dir.cleanup()

    def test_registers_builtin_agents(self):
        agents = intelligence.list_agents()
        names = {agent["name"] for agent in agents}
        self.assertTrue({"Core", "Archivist", "Planner", "Researcher", "Developer", "Guardian"}.issubset(names))

    def test_tracks_working_and_completed_states(self):
        intelligence.record_event("planner", "started", "Criando plano", "plan-123")
        planner = next(agent for agent in intelligence.list_agents() if agent["id"] == "planner")
        self.assertEqual(planner["status"], "working")
        self.assertEqual(planner["current_task"], "plan-123")

        intelligence.record_event("planner", "completed", "Plano criado", "plan-123")
        planner = next(agent for agent in intelligence.list_agents() if agent["id"] == "planner")
        self.assertEqual(planner["status"], "idle")
        self.assertIsNone(planner["current_task"])

    def test_records_learning_and_event_payload(self):
        event = intelligence.record_event(
            "archivist", "learned", "Nova relação identificada",
            payload={"memory_id": "mem-1"},
        )
        self.assertEqual(event["event_type"], "learned")
        events = intelligence.list_events(agent_id="archivist")
        self.assertEqual(events[0]["payload"]["memory_id"], "mem-1")

    def test_registers_agents_created_by_other_agents(self):
        agent, created = intelligence.register_agent("Agent Y", "Coordenação", "developer")
        self.assertTrue(created)
        self.assertEqual(agent["id"], "agent-y")
        self.assertEqual(intelligence.list_events(agent_id="agent-y")[0]["event_type"], "created")

    def test_rejects_unknown_agent_and_event_type(self):
        with self.assertRaisesRegex(ValueError, "Agente não encontrado"):
            intelligence.record_event("missing", "learned", "Teste")
        with self.assertRaisesRegex(ValueError, "Tipo de evento"):
            intelligence.record_event("core", "teleport", "Teste")

    def test_runtime_context_reports_registered_and_working_counts(self):
        intelligence.record_event("developer", "started", "Implementando módulo", "task-9")
        context = intelligence.runtime_context()
        self.assertIn("Agentes registrados: 6.", context)
        self.assertIn("Agentes marcados como trabalhando: 1.", context)
        self.assertIn("Implementando módulo", context)


if __name__ == "__main__":
    unittest.main()
