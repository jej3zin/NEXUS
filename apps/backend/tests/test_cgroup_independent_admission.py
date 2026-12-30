from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus import resources
from nexus.model_router import hardware_budget, route

MIB = 1024 * 1024
HOST = {"total": 16 * 1024 * MIB, "available": 8 * 1024 * MIB}
MODEL = {"name": "fixture:cpu", "digest": "a" * 64, "tasks": ["chat"],
         "context_tokens": 4096, "quantization": "fixture", "device": "cpu",
         "ram_mib": 2048, "vram_mib": 0, "quality": 3, "latency": 3}
INSTALLED = [{"name": MODEL["name"], "digest": MODEL["digest"]}]


class CgroupAdmissionTests(unittest.TestCase):
    def fixture(self, directory, membership_text):
        parent = Path(directory)
        root = parent / "cgroup"
        leaf = root / "user.slice"
        leaf.mkdir(parents=True)
        membership = parent / "membership"
        membership.write_text(membership_text)
        return membership, root, leaf

    def assert_no_admission(self, directory, membership_text, *, finite_v2=False):
        membership, root, leaf = self.fixture(directory, membership_text)
        if finite_v2:
            (leaf / "memory.max").write_text(str(4 * 1024 * MIB))
            (leaf / "memory.current").write_text(str(1 * 1024 * MIB))
        cgroup = resources.cgroup_memory(membership, root)
        effective = resources.effective_memory(HOST, cgroup)
        self.assertEqual(cgroup["status"], "unsupported")
        self.assertIsNone(effective)
        sample = {"ram": HOST, "effective_ram": effective}
        with patch.object(resources, "snapshot", return_value=sample):
            with self.assertRaisesRegex(RuntimeError, "Insufficient or unknown"):
                resources.admit(root)
        gpu = [{"total_mib": 4096, "used_mib": 512}]
        budget = hardware_budget(sample, gpu)
        self.assertIsNone(budget["ram_mib"])
        result = route([MODEL], INSTALLED, budget, "chat", 4096, "balanced")
        self.assertIsNone(result["selected"])
        self.assertEqual(result["rejected"][0]["reason"], "ram")

    def test_v1_memory_does_not_fall_back_to_host_ram(self):
        with TemporaryDirectory() as directory:
            self.assert_no_admission(directory, "5:memory:/legacy\n")

    def test_hybrid_memory_v1_with_unlimited_v2_is_not_unlimited(self):
        with TemporaryDirectory() as directory:
            self.assert_no_admission(directory, "5:memory:/legacy\n0::/user.slice\n")

    def test_hybrid_memory_v1_with_other_controllers_is_not_v2_budget(self):
        with TemporaryDirectory() as directory:
            self.assert_no_admission(directory, "5:cpu,memory:/legacy\n0::/user.slice\n",
                                     finite_v2=True)

    def test_v2_memory_with_unrelated_v1_controller_remains_supported(self):
        with TemporaryDirectory() as directory:
            membership, root, leaf = self.fixture(directory,
                                                  "5:cpu,cpuacct:/legacy\n0::/user.slice\n")
            (leaf / "memory.max").write_text(str(4 * 1024 * MIB))
            (leaf / "memory.current").write_text(str(1 * 1024 * MIB))
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(cgroup, {"status": "limited", "limit": 4 * 1024 * MIB,
                                      "available": 3 * 1024 * MIB})
            effective = resources.effective_memory(HOST, cgroup)
            budget = hardware_budget({"effective_ram": effective}, [])
            self.assertEqual(budget["ram_mib"], 2560)
            self.assertIsNotNone(route([MODEL], INSTALLED, budget,
                                       "chat", 4096, "balanced")["selected"])

    def test_v2_unlimited_retains_host_budget(self):
        with TemporaryDirectory() as directory:
            membership, root, _ = self.fixture(directory, "0::/user.slice\n")
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(cgroup["status"], "unlimited")
            self.assertEqual(resources.effective_memory(HOST, cgroup), HOST)

    def test_no_supported_hierarchy_is_unknown_not_host_budget(self):
        with TemporaryDirectory() as directory:
            membership, root, _ = self.fixture(directory, "5:cpu:/legacy\n")
            cgroup = resources.cgroup_memory(membership, root)
            self.assertEqual(cgroup["status"], "unsupported")
            self.assertIsNone(resources.effective_memory(HOST, cgroup))

    def test_unknown_effective_sample_does_not_fall_back(self):
        self.assertIsNone(resources.admission_ram({"ram": HOST, "effective_ram": None}))
        self.assertEqual(resources.admission_ram({"ram": HOST}), HOST)


if __name__ == "__main__":
    unittest.main(verbosity=2)
