import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import auth


class ApiTokenStorageTests(unittest.TestCase):
    def test_creates_token_in_owner_only_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "nexus" / "api-token"
            with patch.object(auth, "token_file_path", return_value=target):
                token = auth.get_or_create_api_token()
                self.assertGreaterEqual(len(token), 40)
                self.assertEqual(auth.get_or_create_api_token(), token)
                self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode), 0o700)

    def test_rejects_symlink_token_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            real = root / "real-token"
            real.write_text("x" * 60, encoding="ascii")
            target = root / "nexus" / "api-token"
            target.parent.mkdir()
            target.symlink_to(real)
            with patch.object(auth, "token_file_path", return_value=target):
                with self.assertRaisesRegex(RuntimeError, "link simbólico"):
                    auth.get_or_create_api_token()

    def test_constant_time_token_verifier_accepts_only_exact_token(self):
        self.assertTrue(auth.verify_api_token("secret-token", "secret-token"))
        self.assertFalse(auth.verify_api_token("wrong-token", "secret-token"))
        self.assertFalse(auth.verify_api_token(None, "secret-token"))


if __name__ == "__main__":
    unittest.main()
