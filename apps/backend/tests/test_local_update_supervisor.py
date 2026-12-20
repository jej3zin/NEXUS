"""Trusted supervisor contract; real disposable Guardian, simulated systemd."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import provision_guardian
from nexus.local_update_guardian import ACTION, CONSUMER, scope
from nexus.local_update_policy import Candidate
from nexus.local_update_supervisor import supervise_unit


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        legacy_dir, security_dir = root / "legacy", root / "security"
        legacy_dir.mkdir(mode=0o700)
        security_dir.mkdir(mode=0o700)
        policy = Policy(allowed=frozenset({"guardian.stop", "guardian.resume"}),
                        approval_required=frozenset({ACTION}))
        legacy_path = legacy_dir / "guardian.db"
        self.legacy = RuntimeGuardian(legacy_path, policy)
        legacy_path.chmod(0o600)
        self.guardian = provision_guardian(security_dir, legacy_path, policy,
                                           confirmed_quiesced=True)
        self.guardian.set_stopped(False)
        self.candidate = Candidate("a" * 40, "b" * 40)
        self.calls = []
        self.units = []
        self.status = "ActiveState=active\nSubState=exited\nResult=success\nExecMainStatus=0\n"
        self.revoke = False
        runner = patch("nexus.local_update_supervisor.subprocess.run", self.run_systemd)
        runner.start()
        self.addCleanup(runner.stop)

    def run_systemd(self, argv, **kwargs):
        self.calls.append(argv)
        if argv[:3] == ["/usr/bin/systemctl", "--user", "show"]:
            if self.revoke:
                self.guardian.set_stopped(True)
            return subprocess.CompletedProcess(argv, 0, stdout=self.status)
        return subprocess.CompletedProcess(argv, 0)

    def approve(self):
        return self.guardian.approve(ACTION, scope(self.candidate), consumer=CONSUMER)

    def run_validation(self, approval, guardian=None):
        return supervise_unit(guardian or self.guardian, self.candidate, approval,
                              ("/fixture/python", "-I", "-B", "/fixture/executor"),
                              on_unit=self.units.append)

    def assert_stopped(self):
        self.assertEqual(self.calls[-1],
                         ["/usr/bin/systemctl", "--user", "stop", self.units[0]])

    def test_fixed_resource_budget_and_cleanup(self):
        self.assertEqual(self.run_validation(self.approve()), 0)
        launch = self.calls[0]
        self.assertEqual(launch[:2], ["/usr/bin/systemd-run", "--user"])
        self.assertEqual(set(arg for arg in launch if arg.startswith("--property=")), {
            "--property=Type=exec", "--property=RemainAfterExit=yes",
            "--property=KillMode=control-group", "--property=TimeoutStopSec=5s",
            "--property=MemoryMax=4G", "--property=CPUQuota=200%",
            "--property=TasksMax=256", "--property=LimitCORE=0",
            "--property=LimitFSIZE=1G", "--property=LimitNOFILE=1024",
            "--property=RuntimeMaxSec=7200", "--property=UMask=0077",
            "--property=NoNewPrivileges=yes", "--property=StandardOutput=journal",
            "--property=StandardError=journal",
        })
        self.assertRegex(self.units[0], r"^nexus-validation-[0-9a-f]{32}\.service$")
        self.assertEqual(launch[-2:], ["--service-unit", self.units[0]])
        self.assert_stopped()

    def test_guardian_revocation_still_blocks_and_cleans_up(self):
        self.revoke = True
        with self.assertRaises(PermissionError):
            self.run_validation(self.approve())
        self.assert_stopped()

    def test_failed_service_still_blocks_and_cleans_up(self):
        self.status = "ActiveState=failed\nSubState=failed\nResult=exit-code\nExecMainStatus=1\n"
        self.assertEqual(self.run_validation(self.approve()), 1)
        self.assert_stopped()

    def test_unapproved_grant_never_launches(self):
        with self.assertRaises(PermissionError):
            self.run_validation("arbitrary")
        self.assertEqual(self.calls, [])

    def test_nonshared_guardian_never_launches(self):
        with self.assertRaises(PermissionError):
            self.run_validation("arbitrary", self.legacy)
        self.assertEqual(self.calls, [])
