"""Fixed request-scoped provider observations do not confer authority."""
import unittest

from nexus.operational_capabilities import (
    chat_provider_context,
    chat_provider_diagnostic,
)


class ChatProviderAwarenessTests(unittest.TestCase):
    def test_ollama_catalog_and_metadata_only(self):
        self.assertIn("Ollama catalog/metadata accepted", chat_provider_context("ollama", routed=False))
        self.assertNotIn("reviewed route", chat_provider_context("ollama", routed=False))
        text = chat_provider_diagnostic("ollama", routed=False)
        self.assertIn("Ollama", text)
        self.assertIn("catálogo e metadados", text)
        self.assertNotIn("rota revisada", text)
        self.assertIn("não realizou inferência neural", text)

    def test_routed_ollama_distinguishes_catalog_and_route(self):
        text = chat_provider_context("ollama", routed=True)
        self.assertIn("Ollama catalog/metadata and reviewed route accepted", text)
        self.assertIn("rota revisada", chat_provider_diagnostic("ollama", routed=True))

    def test_compatible_providers_are_not_ollama(self):
        for provider, name in (("llamacpp", "llama.cpp"), ("localai", "LocalAI")):
            with self.subTest(provider=provider):
                context = chat_provider_context(provider, routed=True)
                report = chat_provider_diagnostic(provider, routed=True)
                self.assertIn(name + " reviewed route accepted", context)
                self.assertIn(name, report)
                self.assertNotIn("Ollama", context + report)
                self.assertNotIn("metadados", report)

    def test_unrecognized_or_unrouted_alternate_is_unknown(self):
        for provider, routed in (("llamacpp", False), ("localai", False),
                                 ("provider-secret", True), (None, True),
                                 ([], True), ("ollama", "true"), ("ollama", 1)):
            with self.subTest(provider=provider, routed=routed):
                context = chat_provider_context(provider, routed=routed)
                report = chat_provider_diagnostic(provider, routed=routed)
                self.assertIn("provider unconfirmed", context)
                self.assertIn("Provedor não confirmado", report)
                self.assertNotIn("provider-secret", context + report)
                self.assertNotIn("accepted", context)

    def test_neither_preflight_nor_diagnostic_claims_inference_or_availability(self):
        for provider, routed in (("ollama", False), ("ollama", True),
                                 ("llamacpp", True), ("localai", True)):
            with self.subTest(provider=provider, routed=routed):
                self.assertIn("not evidence of completed inference", chat_provider_context(provider, routed=routed))
                report = chat_provider_diagnostic(provider, routed=routed)
                self.assertIn("não realizou inferência neural", report)
                self.assertIn("não confirma disponibilidade futura", report)

    def test_request_observations_do_not_persist_or_cross_providers(self):
        self.assertIn("Ollama", chat_provider_context("ollama", routed=False))
        self.assertIn("provider unconfirmed", chat_provider_context(None, routed=False))
        self.assertNotIn("Ollama", chat_provider_context("localai", routed=True))


if __name__ == "__main__":
    unittest.main()
