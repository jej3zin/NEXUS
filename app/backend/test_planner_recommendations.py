import unittest

from agents.planner import recommend_tool


class ToolRecommendationTests(unittest.TestCase):
    def recommend(self, title, description=""):
        return recommend_tool({
            "title": title,
            "description": description
        })

    def test_recommends_directory_listing(self):
        result = self.recommend("Listar arquivos da pasta vault")
        self.assertEqual(result["recommended_tool"], "list_directory")

    def test_recommends_file_reading(self):
        result = self.recommend(
            "Ler arquivo de configuração",
            "Consultar o conteúdo do arquivo config.json"
        )
        self.assertEqual(result["recommended_tool"], "read_file")

    def test_recommends_file_creation(self):
        result = self.recommend(
            "Criar relatório em Markdown",
            "Gerar um novo documento com o resumo do projeto"
        )
        self.assertEqual(result["recommended_tool"], "create_file")

    def test_does_not_choose_between_multiple_operations(self):
        result = self.recommend(
            "Ler arquivos e criar relatório",
            "Consultar documentos e gerar um novo arquivo"
        )
        self.assertIsNone(result["recommended_tool"])
        self.assertIn("operações distintas", result["tool_recommendation_reason"])

    def test_does_not_invent_unsupported_tools(self):
        result = self.recommend("Pesquisar na internet")
        self.assertIsNone(result["recommended_tool"])

    def test_learning_history_only_adjusts_score(self):
        task = {"title": "Ler arquivo", "description": "Analisar conteúdo do arquivo"}
        without_history = recommend_tool(task, {})
        with_history = recommend_tool(task, {
            "execution_statistics": [{
                "tool": "read_file",
                "successful": 9,
                "failed": 1,
                "success_rate": 90.0,
                "average_duration_seconds": 0.2
            }]
        })
        self.assertEqual(without_history["recommended_tool"], "read_file")
        self.assertEqual(with_history["recommended_tool"], "read_file")
        self.assertGreater(
            with_history["tool_recommendation_score"],
            without_history["tool_recommendation_score"]
        )


    def test_negative_and_unsupported_intents(self):
        for title in ("Não criar arquivo", "Nunca ler arquivo", "Ler ou criar arquivo",
                      "Ler arquivo e excluir documento", "Talvez criar arquivo"):
            with self.subTest(title=title):
                self.assertIsNone(self.recommend(title)["recommended_tool"])

    def test_invalid_history(self):
        task = {"title": "Ler arquivo"}
        baseline = recommend_tool(task)
        for rows in (None, {}, [None, {"tool": []}], [{"tool": "read_file",
                     "successful": -1, "failed": "invalid", "success_rate": float("nan"),
                     "average_duration_seconds": float("inf")}]):
            with self.subTest(rows=rows):
                result = recommend_tool(task, {"execution_statistics": rows})
                self.assertEqual(result["recommended_tool"], "read_file")
                self.assertEqual(result["tool_recommendation_score"], baseline["tool_recommendation_score"])

    def test_shared_policy(self):
        from agents.planner import TOOL_RULES
        from agents.tool_policy import ALLOWED_TOOLS
        self.assertEqual(set(TOOL_RULES), ALLOWED_TOOLS)


if __name__ == "__main__":
    unittest.main()
