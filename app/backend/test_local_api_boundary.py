import unittest

import main


class LocalApiBoundaryTests(unittest.TestCase):
    def test_allows_loopback_cli_without_origin(self):
        self.assertTrue(main.is_allowed_local_api_request("127.0.0.1:8000", None))
        self.assertTrue(main.is_allowed_local_api_request("localhost:8000", None))

    def test_rejects_non_loopback_hosts(self):
        self.assertFalse(main.is_allowed_local_api_request("192.168.1.10:8000", None))
        self.assertFalse(main.is_allowed_local_api_request("example.com", None))

    def test_allows_known_tauri_origins(self):
        for origin in (
            "tauri://localhost",
            "http://tauri.localhost",
            "https://tauri.localhost",
        ):
            with self.subTest(origin=origin):
                self.assertTrue(main.is_allowed_local_api_request("127.0.0.1:8000", origin))

    def test_allows_vite_development_origin_only_on_port_5173(self):
        self.assertTrue(main.is_allowed_local_api_request("127.0.0.1:8000", "http://127.0.0.1:5173"))
        self.assertTrue(main.is_allowed_local_api_request("localhost:8000", "http://localhost:5173"))
        self.assertFalse(main.is_allowed_local_api_request("127.0.0.1:8000", "http://localhost:3000"))

    def test_rejects_external_and_null_origins(self):
        self.assertFalse(main.is_allowed_local_api_request("127.0.0.1:8000", "https://attacker.example"))
        self.assertFalse(main.is_allowed_local_api_request("127.0.0.1:8000", "null"))

    def test_rejects_malformed_origins(self):
        self.assertFalse(main.is_allowed_local_api_request("127.0.0.1:8000", "not a url"))
        self.assertFalse(main.is_allowed_local_api_request("127.0.0.1:8000", "http://localhost:notaport"))


if __name__ == "__main__":
    unittest.main()
