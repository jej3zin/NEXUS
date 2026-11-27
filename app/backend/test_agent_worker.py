import unittest
from unittest.mock import patch

import agent_worker


class AgentWorkerTests(unittest.TestCase):
    def test_worker_dispatches_only_registered_handler(self):
        task = {"id": "task-1", "title": "Analyze memories"}
        calls = []
        handler = lambda item: {"analyzed": True}
        with patch.dict(agent_worker.HANDLERS, {("archivist", "archivist_analysis"): handler}), \
             patch.object(agent_worker, "claim_next_task", return_value=task), \
             patch.object(agent_worker, "heartbeat") as heartbeat_mock, \
             patch.object(agent_worker, "update_task_status") as status_mock, \
             patch.object(agent_worker, "record_event") as event_mock:
            result = agent_worker.run_once()
        self.assertEqual(result, "task-1")
        heartbeat_mock.assert_called_once_with("task-1")
        status_mock.assert_called_once()
        self.assertEqual(status_mock.call_args.args[1], "completed")
        self.assertIn('"analyzed": true', status_mock.call_args.kwargs["result"])

    def test_worker_does_nothing_without_eligible_task(self):
        with patch.object(agent_worker, "claim_next_task", return_value=None):
            self.assertIsNone(agent_worker.run_once())


if __name__ == "__main__":
    unittest.main()
