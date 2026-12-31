import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from nexus import resources


class CpuTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "cgroup"
        self.leaf = self.root / "parent" / "leaf"
        self.leaf.mkdir(parents=True)
        self.membership = Path(self.temp.name) / "membership"
        self.membership.write_text("0::/parent/leaf\n")

    def quota(self, group, content):
        (group / "cpu.max").write_text(content)

    def read(self):
        return resources.cgroup_cpu(self.membership, self.root)

    def test_fractional_tightest_ancestor_limit(self):
        self.quota(self.leaf, "200000 100000")
        self.quota(self.leaf.parent, "50000 100000")
        self.assertEqual(self.read(), {"status": "limited", "quota_cores": .5})

    def test_unlimited_and_inherited_limits(self):
        self.quota(self.leaf, "max 100000")
        self.assertEqual(self.read(), {"status": "unlimited", "quota_cores": None})
        self.quota(self.root, "150000 100000")
        self.assertEqual(self.read(), {"status": "limited", "quota_cores": 1.5})

    def test_invalid_or_missing_membership_stays_unknown(self):
        for value, status in [
            ("3:cpu,cpuacct:/parent/leaf\n", "unsupported"),
            ("3:cpu:/parent/leaf\n0::/parent/leaf\n", "unsupported"),
            ("0::/parent/leaf\n0::/parent\n", "unavailable"),
            ("0::/parent/../leaf\n", "unavailable"),
            ("0::/absent\n", "unavailable"),
        ]:
            with self.subTest(value=value):
                self.membership.write_text(value)
                self.assertEqual(self.read(), {"status": status, "quota_cores": None})

    def test_invalid_quota_never_looks_unlimited(self):
        for value in ("0 100000", "max 0", "5 -1", "1", "no 100000", "10 100000 extra"):
            with self.subTest(value=value):
                self.quota(self.leaf, value)
                self.assertEqual(self.read(), {"status": "unavailable", "quota_cores": None})

    def test_effective_cpu_uses_affinity_and_quota(self):
        for status, quota, affinity, expected in [
            ("limited", .5, {1, 2}, .5),
            ("limited", 8, {1, 2}, 2),
            ("unlimited", None, {1, 2}, 2),
            ("unsupported", None, {1, 2}, None),
            ("unavailable", None, {1, 2}, None),
            ("limited", .5, set(), None),
        ]:
            with self.subTest(status=status, quota=quota, affinity=affinity):
                with patch.object(resources.os, "sched_getaffinity", return_value=affinity), \
                     patch.object(resources, "cgroup_cpu", return_value={"status": status, "quota_cores": quota}), \
                     patch.object(resources.os, "cpu_count", return_value=16):
                    cpu = resources.snapshot(self.root)["cpu"]
                self.assertEqual(cpu["logical"], 16)
                self.assertEqual(cpu["affinity_logical"], len(affinity) or None)
                self.assertEqual(cpu["quota_status"], status)
                self.assertEqual(cpu["quota_cores"], quota)
                self.assertEqual(cpu["effective_logical"], expected)

    @unittest.skipUnless(hasattr(os, "sched_setaffinity"), "Linux affinity required")
    def test_real_subprocess_affinity(self):
        # Restrict only the disposable child; no host setting is changed.
        script = """import os, tempfile
from nexus import resources
before = os.cpu_count()
os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
with tempfile.TemporaryDirectory() as root:
    cpu = resources.snapshot(root)["cpu"]
assert cpu["logical"] == before, cpu
assert cpu["affinity_logical"] == 1, cpu
assert cpu["effective_logical"] is None or 0 < cpu["effective_logical"] <= 1, cpu
print(cpu)
"""
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
