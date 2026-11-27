import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import web_intelligence as web


class WebIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        web.DB_PATH = Path(self.temp.name) / "test.db"
        web.init_web_intelligence()

    def tearDown(self):
        self.temp.cleanup()

    def test_internet_disabled_by_default(self):
        self.assertFalse(web.get_settings()["enabled"])

    def test_requires_explicit_domain_allowlist(self):
        web.set_settings(True, ["example.com"])
        with patch.object(web.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            self.assertEqual(web._validate_public_url("https://docs.example.com/page", ["example.com"]),
                             "docs.example.com")
        with self.assertRaises(PermissionError):
            web._validate_public_url("https://example.org", ["example.com"])

    def test_rejects_non_https_and_credentials(self):
        with self.assertRaises(ValueError):
            web._validate_public_url("http://example.com", ["example.com"])
        with self.assertRaises(ValueError):
            web._validate_public_url("https://user:pass@example.com", ["example.com"])

    def test_rejects_empty_allowlist(self):
        with self.assertRaises(PermissionError):
            web._validate_public_url("https://example.com", [])


if __name__ == "__main__":
    unittest.main()
