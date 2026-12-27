import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest import TestCase, mock

from nexus.storage_plan import digest, preview, SLOTS, MAX_BYTES
from nexus.storage_inventory import InventoryDeadline


class StoragePlanTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.profile = self.root / "foundation"
        self.profile.mkdir(mode=0o700)
        self.db = self.profile / "nexus.db"
        self.db.write_bytes(b"not opened")
        self.db.chmod(0o600)
        self.models = self.root / "ollama"
        self.models.mkdir(mode=0o700)
        self.plan_root = self.root / "candidate"
        self.plan_root.mkdir(mode=0o700)

    def plan(self, root=None, reserve=1024, requested=0, **kwargs):
        return preview(plan_root=str(self.plan_root if root is None else root),
                       reserve_bytes=reserve, requested_bytes=requested,
                       foundation_root=str(self.profile), ollama_root=str(self.models),
                       env={}, **kwargs)

    def test_preview_no_mutation_or_data_read(self):
        original = self.db.stat()
        real_open = os.open
        def open_meta(path, flags, *a, **kw):
            self.assertTrue(flags & os.O_PATH)
            self.assertFalse(flags & (os.O_CREAT | os.O_RDWR | os.O_WRONLY | os.O_TRUNC))
            return real_open(path, flags, *a, **kw)
        with mock.patch("os.open", side_effect=open_meta), \
                mock.patch("builtins.open", side_effect=AssertionError("reads")), \
                mock.patch("sqlite3.connect", side_effect=AssertionError("DB")), \
                mock.patch("os.listdir", side_effect=AssertionError("listing")), \
                mock.patch("os.scandir", side_effect=AssertionError("listing")), \
                mock.patch("socket.socket", side_effect=AssertionError("network")):
            plan = self.plan()
        self.assertEqual(plan["status"], "preview_only")
        self.assertFalse(plan["migration_authorized"])
        self.assertFalse(plan["apply_supported"])
        self.assertFalse(plan["content_verified"])
        self.assertFalse(plan["active_installation_verified"])
        self.assertEqual(plan["inventory_sha256"], digest(plan["inventory"]))
        fingerprint = plan.pop("plan_sha256")
        self.assertEqual(fingerprint, digest(plan))
        self.assertTrue(plan["capacity"]["budget_satisfied"])
        self.assertFalse(plan["capacity"]["request_verified"])
        self.assertEqual({item["namespace"] for item in plan["candidate_slots"]}, set(SLOTS))
        self.assertTrue(all(item["status"] == "missing" for item in plan["candidate_slots"]))
        self.assertEqual(list(self.plan_root.iterdir()), [])
        after = self.db.stat()
        self.assertEqual((after.st_ino, after.st_size, after.st_mtime_ns, after.st_atime_ns),
                         (original.st_ino, original.st_size, original.st_mtime_ns, original.st_atime_ns))
        for name in ("agents", "dots", "skills", "memory", "knowledge", "model_catalog"):
            self.assertEqual(plan["logical_domains"][name]["strategy"], "retain_shared_database")
        self.assertEqual(plan["logical_domains"]["ollama"]["strategy"], "retain_provider_root")
        self.assertEqual(plan["logical_domains"]["guardian"]["strategy"], "retain_security_boundary")
        self.assertTrue(all(not x["transfer_proposed"] for x in plan["logical_domains"].values()))
        self.assertNotIn("Guardian", SLOTS)
        self.assertNotIn("Library", SLOTS)

    def test_budget_unknown_invalid_and_digest_changes(self):
        self.assertIn("requested_capacity_unknown", self.plan(requested=None)["blockers"])
        for reserve, request in ((0, 0), (-1, 0), (True, 0), (1, -1), (1, False),
                                 (MAX_BYTES, 1), (MAX_BYTES+1, None)):
            with self.subTest(reserve=reserve, request=request):
                with self.assertRaises(ValueError):
                    self.plan(reserve=reserve, requested=request)
        # Freeze physical capacity to isolate change in the intent fingerprint.
        stats = SimpleNamespace(f_frsize=4096, f_blocks=1000, f_bavail=500, f_flag=0)
        with mock.patch("os.fstatvfs", return_value=stats):
            self.assertNotEqual(self.plan(requested=0)["plan_sha256"],
                                self.plan(requested=1)["plan_sha256"])

    def test_capacity_insufficient_and_readonly(self):
        for free, flags, expected in ((1, 0, "insufficient_capacity"),
                                      (50, os.ST_RDONLY, "target_not_writable")):
            with self.subTest(free=free, flags=flags), mock.patch("os.fstatvfs", return_value=
                    SimpleNamespace(f_frsize=4096, f_blocks=100, f_bavail=free, f_flag=flags)):
                plan = self.plan(reserve=8192, requested=4096)
                self.assertIn(expected, plan["blockers"])
                self.assertEqual(plan["status"], "blocked")
        with mock.patch("os.fstatvfs", return_value=SimpleNamespace(
                f_frsize=0, f_blocks=100, f_bavail=1, f_flag=0)):
            self.assertIsNone(self.plan()["capacity"])

    def test_no_write_access_observed(self):
        real = os.access
        def deny_write(path, mode, *a, **kw):
            return False if mode & os.W_OK else real(path, mode, *a, **kw)
        with mock.patch("os.access", side_effect=deny_write):
            self.assertIn("target_not_writable", self.plan()["blockers"])

    def test_missing_unsafe_and_overlap_never_measured(self):
        alias = self.root / "alias"
        alias.symlink_to(self.plan_root, target_is_directory=True)
        for path in (self.root/"missing", alias, self.profile, self.models, self.root, "/tmp/../tmp"):
            with self.subTest(path=path), mock.patch("os.fstatvfs", side_effect=AssertionError("capacity")):
                result = self.plan(root=path)
                self.assertEqual(result["status"], "blocked")
                self.assertIsNone(result["capacity"])
        self.assertFalse((self.root/"missing").exists())

    def test_existing_slot_no_overwrite_and_symlink_denied(self):
        slot = self.plan_root / "Models"
        slot.mkdir(mode=0o700)
        marker = slot / "marker"
        marker.write_text("do not touch")
        alias = self.plan_root / "Backups"
        alias.symlink_to(self.profile, target_is_directory=True)
        result = self.plan()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual({x["namespace"] for x in result["target_conflicts"]}, {"Models", "Backups"})
        self.assertEqual(marker.read_text(), "do not touch")
        self.assertTrue(alias.is_symlink())

    def test_disconnected_library_placeholder_never_candidate(self):
        with mock.patch("nexus.storage_inventory.inspect_volume", return_value={"status": "disconnected"}):
            result = self.plan(library_mount=str(self.plan_root), library_uuid="fixture-uuid")
        self.assertEqual(result["logical_domains"]["library"]["status"], "disconnected")
        self.assertEqual(result["status"], "blocked")
        self.assertIsNone(result["capacity"])

    def test_source_replacement_and_target_drift(self):
        import nexus.storage_plan as module
        real = module._walk
        count = 0
        def changing(path, check):
            nonlocal count
            fd, chain = real(path, check)
            if path == self.plan_root:
                count += 1
                if count > 1:
                    chain = (*chain[:-1], (0, 0, 0, 0, 0))
            return fd, chain
        with mock.patch.object(module, "_walk", side_effect=changing):
            result = self.plan()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["proposed_root"]["reason"], "target_changed")
        def source_changed(path, check):
            fd, chain = real(path, check)
            if path == self.models:
                chain = (*chain[:-1], (0, 0, 0, 0, 0))
            return fd, chain
        with mock.patch.object(module, "_walk", side_effect=source_changed):
            result = self.plan()
        self.assertIn({"domain": "ollama", "reason": "source_changed"}, result["target_conflicts"])

    def test_ancestor_alias_detected_by_component_identity(self):
        import nexus.storage_plan as module
        real = module._walk
        source_stat = self.models.stat()
        def aliased(path, check):
            fd, chain = real(path, check)
            if path == self.plan_root:
                fake_parent = (source_stat.st_dev, source_stat.st_ino, *chain[0][2:])
                chain = (fake_parent, *chain[1:])
            return fd, chain
        with mock.patch.object(module, "_walk", side_effect=aliased), \
                mock.patch("os.fstatvfs", side_effect=AssertionError("capacity")):
            result = self.plan()
        self.assertIn({"domain": "ollama", "reason": "target_aliases_source"}, result["target_conflicts"])
        self.assertEqual(result["status"], "blocked")

    def test_source_conflict_and_deadline(self):
        self.assertIn("source_inventory_conflict", self.plan(gguf_root=str(self.models))["blockers"])
        with mock.patch("nexus.storage_plan.monotonic", side_effect=[0, 6]):
            with self.assertRaises(InventoryDeadline):
                self.plan()

    def test_cli_preview(self):
        script = Path(__file__).resolve().parents[3] / "scripts/inventory_nexus_storage.py"
        result = subprocess.run([sys.executable, str(script), "--foundation-root", str(self.profile),
                                 "--ollama-root", str(self.models), "--plan-root", str(self.plan_root),
                                 "--reserve-mib", "1", "--requested-mib", "0"],
                                env={"PATH": os.environ.get("PATH", "")}, capture_output=True,
                                text=True, timeout=10, check=True)
        self.assertEqual(json.loads(result.stdout)["status"], "preview_only")
        self.assertEqual(result.stderr, "")
        self.assertEqual(list(self.plan_root.iterdir()), [])
