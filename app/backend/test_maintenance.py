import unittest
from unittest.mock import patch, Mock
import maintenance


class MaintenanceTests(unittest.TestCase):
    def test_fixed_command_uses_argument_list_without_shell(self):
        fake = Mock(returncode=0, stdout="ok", stderr="")
        with patch.object(maintenance.shutil, "which", return_value="/usr/bin/pacman"), \
             patch.object(maintenance.subprocess, "run", return_value=fake) as run:
            result = maintenance._run_fixed(["pacman", "-Qu"])
        self.assertEqual(result["returncode"], 0)
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["/usr/bin/pacman", "-Qu"])
        self.assertFalse(kwargs.get("shell", False))
        self.assertEqual(kwargs["timeout"], 12)

    def test_missing_command_is_reported_without_execution(self):
        with patch.object(maintenance.shutil, "which", return_value=None), \
             patch.object(maintenance.subprocess, "run") as run:
            result = maintenance._run_fixed(["pacman", "-Qu"])
        self.assertFalse(result["available"])
        run.assert_not_called()

    def test_timeout_is_bounded_and_reported(self):
        import subprocess
        with patch.object(maintenance.shutil, "which", return_value="/usr/bin/pacman"), \
             patch.object(maintenance.subprocess, "run", side_effect=subprocess.TimeoutExpired("pacman", 1)):
            result = maintenance._run_fixed(["pacman", "-Qu"], timeout=1)
        self.assertIsNone(result["returncode"])
        self.assertIn("Timeout", result["stderr"])


if __name__ == "__main__":
    unittest.main()
