from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus import resources
from nexus.model_router import hardware_budget, route

MIB = 1024 * 1024
HOST = {"total": 16 * 1024 * MIB, "available": 8 * 1024 * MIB}
PROFILE = {"name": "fixture:cpu", "digest": "a" * 64, "tasks": ["chat"],
           "context_tokens": 4096, "quantization": "fixture", "device": "cpu",
           "ram_mib": 1024, "vram_mib": 0, "quality": 3, "latency": 3}
INSTALLED = [{"name": PROFILE["name"], "digest": PROFILE["digest"]}]


class MemoryPressureAdmissionTests(unittest.TestCase):
    def fixture(self, directory):
        parent = Path(directory)
        root = parent / "cgroup"
        leaf = root / "user.slice" / "nexus.scope"
        leaf.mkdir(parents=True)
        membership = parent / "membership"
        membership.write_text("0::/user.slice/nexus.scope\n")
        return membership, root, leaf

    def files(self, group, *, maximum="max", high="max", current=None):
        (group / "memory.max").write_text(str(maximum))
        (group / "memory.high").write_text(str(high))
        if current is not None:
            (group / "memory.current").write_text(str(current))

    def assert_blocked(self, root, cgroup):
        effective = resources.effective_memory(HOST, cgroup)
        sample = {"ram": HOST, "effective_ram": effective}
        with patch.object(resources, "snapshot", return_value=sample):
            with self.assertRaises(RuntimeError):
                resources.admit(root)
        budget = hardware_budget(sample, [])
        self.assertIsNone(route([PROFILE], INSTALLED, budget,
                                "chat", 2048, "balanced")["selected"])

    def test_finite_high_without_hard_limit_is_conservative_headroom(self):
        with TemporaryDirectory() as directory:
            membership, root, leaf = self.fixture(directory)
            self.files(leaf, high=2048 * MIB, current=1800 * MIB)
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(cgroup["status"], "unlimited")
            self.assertIsNone(cgroup["limit"])
            self.assertEqual(cgroup.get("high_limit"), 2048 * MIB)
            self.assertEqual(cgroup.get("high_available"), 248 * MIB)
            self.assertEqual(resources.effective_memory(HOST, cgroup),
                             {"total": HOST["total"], "available": 248 * MIB})
            self.assert_blocked(root, cgroup)

    def test_shared_ancestor_high_is_more_restrictive_than_child(self):
        with TemporaryDirectory() as directory:
            membership, root, leaf = self.fixture(directory)
            self.files(leaf, maximum=4096 * MIB, high=3072 * MIB, current=512 * MIB)
            self.files(leaf.parent, maximum=8192 * MIB, high=4096 * MIB,
                       current=3900 * MIB)
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(cgroup["limit"], 4096 * MIB)
            self.assertEqual(cgroup["available"], 3584 * MIB)
            self.assertEqual(cgroup.get("high_limit"), 3072 * MIB)
            self.assertEqual(cgroup.get("high_available"), 196 * MIB)
            self.assert_blocked(root, cgroup)

    def test_already_above_high_reports_zero_budget(self):
        with TemporaryDirectory() as directory:
            membership, root, leaf = self.fixture(directory)
            self.files(leaf, maximum=4096 * MIB, high=2048 * MIB, current=2304 * MIB)
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(cgroup.get("high_available"), 0)
            self.assertEqual(resources.effective_memory(HOST, cgroup)["available"], 0)
            self.assert_blocked(root, cgroup)

    def test_invalid_or_unmeasurable_finite_high_is_unknown(self):
        for high, current in (("invalid", 1024), ("-1", 1024), (2048, None),
                              (2048, "invalid")):
            with self.subTest(high=high, current=current), TemporaryDirectory() as directory:
                membership, root, leaf = self.fixture(directory)
                self.files(leaf, high=high, current=current)
                cgroup = resources.cgroup_memory(membership, root)
                self.assertEqual(cgroup["status"], "unavailable")
                self.assertIsNone(resources.effective_memory(HOST, cgroup))
                self.assert_blocked(root, cgroup)

    def test_hard_limit_still_applies_when_high_is_larger(self):
        with TemporaryDirectory() as directory:
            membership, root, leaf = self.fixture(directory)
            self.files(leaf, maximum=1024 * MIB, high=4096 * MIB, current=768 * MIB)
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(resources.effective_memory(HOST, cgroup),
                             {"total": 1024 * MIB, "available": 256 * MIB})
            self.assert_blocked(root, cgroup)

    def test_unbounded_high_preserves_existing_v2_contract(self):
        with TemporaryDirectory() as directory:
            membership, root, leaf = self.fixture(directory)
            self.files(leaf, maximum=4096 * MIB, high="max", current=1024 * MIB)
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(cgroup, {"status": "limited", "limit": 4096 * MIB,
                                      "available": 3072 * MIB})
            budget = hardware_budget({"effective_ram": resources.effective_memory(HOST, cgroup)}, [])
            self.assertEqual(budget["ram_mib"], 2560)
            self.assertIsNotNone(route([PROFILE], INSTALLED, budget,
                                       "chat", 2048, "balanced")["selected"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
