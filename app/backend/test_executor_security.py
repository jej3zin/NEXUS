import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents import executor


class ExecutorSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.vault = self.root / "vault"
        self.exports = self.root / "exports"
        self.vault.mkdir()
        self.exports.mkdir()
        self.roots_patcher = patch.object(
            executor,
            "ALLOWED_ROOTS",
            {"vault": self.vault, "exports": self.exports},
        )
        self.roots_patcher.start()

    def tearDown(self):
        self.roots_patcher.stop()
        self.temp_dir.cleanup()

    def test_rejects_unknown_argument_keys(self):
        with self.assertRaisesRegex(ValueError, "argumentos não permitidos"):
            executor.validate_tool_arguments(
                "read_file",
                {"area": "vault", "path": "notes.md", "shell": "true"},
            )

    def test_rejects_parent_traversal(self):
        with self.assertRaisesRegex(ValueError, "permanecer dentro"):
            executor.validate_tool_arguments(
                "read_file",
                {"area": "vault", "path": "../secret.txt"},
            )

    def test_rejects_absolute_paths(self):
        with self.assertRaisesRegex(ValueError, "permanecer dentro"):
            executor.validate_tool_arguments(
                "read_file",
                {"area": "vault", "path": "/etc/passwd"},
            )

    def test_rejects_null_bytes_and_backslashes(self):
        for unsafe_path in ("notes\x00.md", "folder\\notes.md"):
            with self.subTest(path=repr(unsafe_path)):
                with self.assertRaisesRegex(ValueError, "Caminho inválido"):
                    executor.validate_tool_arguments(
                        "read_file",
                        {"area": "vault", "path": unsafe_path},
                    )

    def test_rejects_symlink_components(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("secret", encoding="utf-8")
        (self.vault / "shortcut").symlink_to(outside, target_is_directory=True)

        with self.assertRaisesRegex(ValueError, "Links simbólicos"):
            executor.resolve_safe_path("vault", "shortcut/secret.txt")

    def test_rejects_oversized_file_content(self):
        with self.assertRaisesRegex(ValueError, "excede o limite"):
            executor.validate_tool_arguments(
                "create_file",
                {
                    "area": "vault",
                    "path": "large.txt",
                    "content": "x" * (executor.MAX_WRITE_SIZE + 1),
                },
            )

    def test_rejects_unapproved_tool(self):
        with self.assertRaisesRegex(ValueError, "Ferramenta não autorizada"):
            executor.validate_tool_arguments("run_shell", {"command": "id"})

    def test_list_directory_defaults_to_area_root(self):
        (self.vault / "note.md").write_text("hello", encoding="utf-8")
        result = executor.execute_tool("list_directory", {"area": "vault"})

        self.assertEqual(result["entries"], [{"name": "note.md", "type": "file"}])


if __name__ == "__main__":
    unittest.main()
