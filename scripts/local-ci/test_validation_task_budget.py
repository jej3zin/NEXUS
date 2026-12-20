"""Task telemetry with synthetic cgroup-v2 files, not live process stress."""
import importlib.util
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location(
    "validate_candidate", Path(__file__).with_name("validate-candidate.py"))
executor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(executor)
UNIT = "nexus-validation-" + "a" * 32 + ".service"


class TaskBudgetTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.cgroup_file = root / "self-cgroup"
        self.cgroup_root = root / "cgroup"
        self.group = self.cgroup_root / "user.slice" / UNIT
        self.group.mkdir(parents=True)
        self.cgroup_file.write_text("0::/user.slice/" + UNIT + "\n")
        for name, value in {"pids.current": "4", "pids.max": "256",
                            "pids.peak": "147", "pids.events": "max 0"}.items():
            (self.group / name).write_text(value + "\n")

    def snapshot(self):
        return executor.task_budget_snapshot(
            UNIT, cgroup_file=self.cgroup_file, cgroup_root=self.cgroup_root)

    def test_service_counters(self):
        self.assertEqual(self.snapshot(), {"available": True, "current": 4,
                                          "limit": 256, "peak": 147, "max_events": 0})

    def test_rejection_is_not_hidden(self):
        (self.group / "pids.events").write_text("max 3\n")
        self.assertEqual(self.snapshot()["max_events"], 3)

    def test_missing_peak_is_not_reported_as_zero(self):
        (self.group / "pids.peak").unlink()
        self.assertIs(self.snapshot()["available"], False)

    def test_malformed_counter_is_not_reported_as_zero(self):
        (self.group / "pids.peak").write_text("invalid\n")
        self.assertIs(self.snapshot()["available"], False)

    def test_duplicate_events_are_rejected(self):
        (self.group / "pids.events").write_text("max 1\nmax 0\n")
        self.assertIs(self.snapshot()["available"], False)

    def test_wrong_service_is_rejected(self):
        self.cgroup_file.write_text("0::/user.slice/other.service\n")
        self.assertIs(self.snapshot()["available"], False)

    def test_unbounded_limit_is_visible(self):
        (self.group / "pids.max").write_text("max\n")
        self.assertEqual(self.snapshot()["limit"], "max")
