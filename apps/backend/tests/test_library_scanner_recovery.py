import os
from pathlib import Path
import tempfile
from contextlib import contextmanager
from threading import RLock
import unittest
from unittest.mock import patch

from nexus.library_scanner_admission import admission, AdmissionUnavailable
from nexus import library_scanner_recovery as recovery

UNIT = "nexus-scan-" + "a"*32 + ".service"
OTHER = "nexus-scan-" + "b"*32 + ".service"
LOCK = "nexus-scanner-qualification.lock"


class _TestGuardian:
    """Isolated simulation of the Guardian's allow/epoch/publication contract."""
    def __init__(self, allowed=True):
        self.lock = RLock()
        self.epoch = 0
        self.stopped = False
        self.allowed = allowed
        self.actions = []

    def require(self, action):
        self.actions.append(action)
        if not self.allowed or self.stopped:
            raise PermissionError(action)

    def status(self):
        return {"stopped": self.stopped}

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if not self.allowed or self.stopped or self.epoch != epoch:
                raise PermissionError("Revoked")
            if actions != (recovery.RECOVER,):
                raise AssertionError(actions)
            yield


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.marker = self.root / LOCK
        with admission(self.root) as lease:
            lease.begin(UNIT)
        self.original = self.marker.read_bytes()
        self.inode = self.marker.stat().st_ino
        self.guardian = _TestGuardian()

    def recover(self, unit=UNIT, cancelled=lambda: False):
        return recovery.guarded_recover_admission(self.guardian, unit,
                                                   cancelled=cancelled, runtime=self.root)

    def retained(self):
        self.assertEqual(self.marker.read_bytes(), self.original)
        self.assertEqual(self.marker.stat().st_ino, self.inode)
        with self.assertRaises(AdmissionUnavailable), admission(self.root):
            pass

    def test_confirmed_releases_same_inode(self):
        with patch.object(recovery, "_safe_to_reconcile", return_value=True) as probe:
            self.assertEqual(self.recover(), UNIT)
            probe.assert_called_once_with(UNIT)
        self.assertEqual(self.guardian.actions, [recovery.RECOVER])
        self.assertEqual(self.marker.stat().st_ino, self.inode)
        self.assertEqual(self.marker.read_bytes(), b"")
        with admission(self.root):
            pass

    def test_denied_mismatched_malformed_or_cancelled(self):
        with patch.object(recovery, "_safe_to_reconcile") as probe:
            self.guardian.allowed = False
            with self.assertRaises(PermissionError):
                self.recover()
            self.guardian.allowed = True
            with self.assertRaises(AdmissionUnavailable):
                self.recover(OTHER)
            with self.assertRaises(ValueError):
                self.recover("other.service")
            with self.assertRaises(InterruptedError):
                self.recover(cancelled=lambda: True)
            probe.assert_not_called()
        self.retained()

    def test_unknown_active_or_pending_retains_marker(self):
        with patch.object(recovery, "_safe_to_reconcile", return_value=False):
            with self.assertRaises(AdmissionUnavailable):
                self.recover()
        self.retained()

    def test_revoked_during_probe_retains_marker(self):
        def revoke(unit):
            self.guardian.epoch += 1
            return True
        with patch.object(recovery, "_safe_to_reconcile", side_effect=revoke):
            with self.assertRaises(PermissionError):
                self.recover()
        self.retained()

    def test_marker_identity_rechecked_before_clear(self):
        def modify(unit):
            self.marker.write_bytes((OTHER+"\n").encode())
            return True
        with patch.object(recovery, "_safe_to_reconcile", side_effect=modify):
            with self.assertRaises(AdmissionUnavailable):
                self.recover()
        self.assertEqual(self.marker.read_bytes(), (OTHER+"\n").encode())

    def test_existing_flock_blocks_recovery(self):
        from nexus.library_scanner_admission import _recovery_lease
        with _recovery_lease(UNIT, self.root):
            with patch.object(recovery, "_safe_to_reconcile") as probe:
                with self.assertRaises(AdmissionUnavailable):
                    self.recover()
                probe.assert_not_called()
        self.retained()

    def test_manager_reports_must_be_complete(self):
        valid = "LoadState=not-found\nActiveState=inactive\nMainPID=0\nControlPID=0\nControlGroup=\n"
        with patch.object(recovery, "_manager", return_value=(1, valid)):
            self.assertEqual(recovery._unit_status(UNIT), "")
        for output in (valid.replace("MainPID=0", "MainPID=123"),
                       valid.replace("ControlPID=0", "ControlPID=123"),
                       valid.replace("ActiveState=inactive", "ActiveState=active"),
                       valid.replace("ControlGroup=\n", ""),
                       valid+"LoadState=not-found\n"):
            with patch.object(recovery, "_manager", return_value=(1, output)):
                self.assertIsNone(recovery._unit_status(UNIT))
        with patch.object(recovery, "_manager", return_value=(1, "")):
            self.assertIsNone(recovery._unit_status(UNIT))

    def test_jobs_and_launchers_and_cgroup_are_checked(self):
        with patch.object(recovery, "_manager", return_value=(0, f"123 {UNIT} start waiting\n")):
            self.assertFalse(recovery._jobs_empty(UNIT))
        with patch.object(recovery, "_manager", return_value=(0, "")):
            self.assertTrue(recovery._jobs_empty(UNIT))
        for status, jobs, launcher, group, expected in [
            ("", True, True, True, True),
            (None, True, True, True, False),
            ("", False, True, True, False),
            ("", True, False, True, False),
            ("", True, True, False, False),
        ]:
            with patch.object(recovery, "_unit_status", return_value=status), patch.object(
                recovery, "_jobs_empty", return_value=jobs), patch.object(
                recovery, "_launchers_absent", return_value=launcher), patch.object(
                recovery, "_cgroups_empty", return_value=group):
                self.assertEqual(recovery._safe_to_reconcile(UNIT), expected)

    def test_real_guardian_permission_and_revocation(self):
        from nexus.guardian import RuntimeGuardian, Policy
        guardian = RuntimeGuardian(self.root/"guardian.sqlite",
            Policy(allowed=frozenset({recovery.RECOVER, "guardian.stop", "guardian.resume"})))
        denied = RuntimeGuardian(self.root/"denied.sqlite", Policy())
        with patch.object(recovery, "_safe_to_reconcile") as probe:
            with self.assertRaises(PermissionError):
                recovery.guarded_recover_admission(denied, UNIT,
                    cancelled=lambda: False, runtime=self.root)
            probe.assert_not_called()
        self.retained()

        def revoke(unit):
            guardian.set_stopped(True)
            return True
        with patch.object(recovery, "_safe_to_reconcile", side_effect=revoke):
            with self.assertRaises(PermissionError):
                recovery.guarded_recover_admission(guardian, UNIT,
                    cancelled=lambda: False, runtime=self.root)
        self.retained()
        guardian.set_stopped(False)
        with patch.object(recovery, "_safe_to_reconcile", return_value=True):
            self.assertEqual(recovery.guarded_recover_admission(guardian, UNIT,
                cancelled=lambda: False, runtime=self.root), UNIT)
        self.assertTrue(guardian.audit(action=recovery.RECOVER))
        self.assertEqual(self.marker.read_bytes(), b"")

    def test_cgroup_descendant_population_and_missing_root(self):
        cgroup = self.root / "cgroup"
        cgroup.mkdir()
        (cgroup / "cgroup.events").write_text("populated 1\n")
        service = cgroup / "app.slice" / UNIT
        service.mkdir(parents=True)
        events = service / "cgroup.events"
        with patch.object(recovery, "_cgroup_root", return_value=cgroup):
            events.write_text("populated 1\nfrozen 0\n")
            self.assertFalse(recovery._cgroups_empty(UNIT, ""))
            events.write_text("populated 0\nfrozen 0\n")
            self.assertTrue(recovery._cgroups_empty(UNIT, ""))
            events.write_text("populated 0\npopulated 1\n")
            self.assertFalse(recovery._cgroups_empty(UNIT, ""))
        with patch.object(recovery, "_cgroup_root", return_value=self.root/"absent"):
            self.assertFalse(recovery._cgroups_empty(UNIT, ""))


if __name__ == "__main__":
    unittest.main()
