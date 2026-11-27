import unittest
from unittest.mock import patch

import main


class ChatMemoryContextTests(unittest.TestCase):
    def test_formats_retrieved_memories_for_chat(self):
        with patch.object(main, "hybrid_search", return_value={
            "results": [
                {
                    "id": "memory-1",
                    "type": "decision",
                    "project": "NEXUS",
                    "content": "O NEXUS usa SQLite como fonte operacional.",
                }
            ],
            "warnings": [],
        }):
            context = main.retrieve_chat_memory_context("Como o NEXUS armazena dados?")

        self.assertIn("SQLite como fonte operacional", context)
        self.assertIn("decision", context)
        self.assertIn("NEXUS", context)

    def test_returns_empty_context_when_retrieval_fails(self):
        with patch.object(main, "hybrid_search", side_effect=RuntimeError("index offline")):
            context = main.retrieve_chat_memory_context("Uma pergunta")

        self.assertEqual(context, "")

    def test_empty_query_does_not_search(self):
        with patch.object(main, "hybrid_search") as search:
            context = main.retrieve_chat_memory_context("   ")

        self.assertEqual(context, "")
        search.assert_not_called()


if __name__ == "__main__":
    unittest.main()
