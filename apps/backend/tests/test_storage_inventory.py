from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase, mock

from nexus.storage_inventory import inventory, InventoryDeadline


class StorageInventoryTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.profile = self.root / "foundation"
        self.profile.mkdir(mode=0o700)
        self.db = self.profile / "nexus.db"
        self.db.write_bytes(b"not SQLite: private fixture")
        self.db.chmod(0o600)
        self.models = self.root / "models"
        self.models.mkdir()
        (self.models / "opaque-model").write_bytes(b"never read")

    def run_inventory(self, **kwargs):
        return inventory(foundation_root=str(self.profile), env={}, **kwargs)

    def test_shared_domains_and_no_data_reads_or_writes(self):
        before = self.db.stat()
        real_open = os.open

        def metadata_open(path, flags, *args, **kwargs):
            self.assertTrue(flags & os.O_PATH)
            self.assertFalse(flags & (os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_RDWR))
            return real_open(path, flags, *args, **kwargs)

        with mock.patch("os.open", side_effect=metadata_open), \
                mock.patch("os.listdir", side_effect=AssertionError("listing")), \
                mock.patch("os.scandir", side_effect=AssertionError("listing")), \
                mock.patch("builtins.open", side_effect=AssertionError("read")), \
                mock.patch("sqlite3.connect", side_effect=AssertionError("db")), \
                mock.patch("socket.socket", side_effect=AssertionError("network")):
            report = self.run_inventory(ollama_root=str(self.models))
        loc = report["locations"]
        self.assertEqual(loc["database"]["status"], "observed")
        self.assertEqual(loc["ollama"]["status"], "observed")
        for name in ("agents", "dots", "skills", "memory", "knowledge", "model_catalog"):
            self.assertEqual(report["domains"][name], {"location": "database", "shared_store": True})
        self.assertEqual(report["domains"]["guardian"]["location"], "database")
        self.assertEqual(loc["logs"]["status"], "missing")
        self.assertFalse(report["migration_authorized"])
        self.assertFalse(report["authority_verified"])
        self.assertFalse(report["inference_executed"])
        after = self.db.stat()
        for name in ("st_ino", "st_size", "st_atime_ns", "st_mtime_ns", "st_ctime_ns"):
            self.assertEqual(getattr(before, name), getattr(after, name))
        self.assertFalse((self.profile / "logs").exists())

    def test_xdg_and_ollama_environment_claim_without_fallback_search(self):
        xdg = self.root / "xdg"
        target = xdg / "nexus" / "foundation"
        target.mkdir(parents=True, mode=0o700)
        result = inventory(env={"XDG_DATA_HOME": str(xdg), "OLLAMA_MODELS": str(self.models)})
        self.assertEqual(result["locations"]["foundation"]["path"], str(target))
        self.assertEqual(result["locations"]["ollama"]["source"], "OLLAMA_MODELS_claim")
        result = inventory(env={}, home=self.root)
        self.assertEqual(result["locations"]["foundation"]["path"],
                         str(self.root / ".local/share/nexus/foundation"))
        self.assertEqual(result["locations"]["ollama"]["status"], "not_configured")

    def test_invalid_paths_not_probed_or_echoed(self):
        for raw in ("relative", "/", "/tmp/../secret", "/tmp//secret", "/proc/self",
                    "/dev/shm", "/tmp/secret\n", "/tmp/" + "a"*256, "/"+"a/"*33+"b"):
            with self.subTest(raw=raw):
                result = inventory(foundation_root=raw, env={})
                self.assertEqual(result["locations"]["foundation"]["status"], "blocked")
                self.assertNotIn("path", result["locations"]["foundation"])
                self.assertNotEqual(result["locations"]["database"]["status"], "observed")

    def test_symlink_leaf_ancestor_and_db_hardlink(self):
        link = self.root / "link"
        link.symlink_to(self.models, target_is_directory=True)
        self.assertEqual(self.run_inventory(ollama_root=str(link))["locations"]["ollama"]["status"], "blocked")
        self.assertEqual(self.run_inventory(ollama_root=str(link / "child"))["locations"]["ollama"]["status"], "blocked")
        os.link(self.db, self.root / "alias")
        self.assertEqual(self.run_inventory()["locations"]["database"]["reason"], "hardlink")

    def test_wrong_type_and_permissions(self):
        pipe = self.root / "pipe"
        os.mkfifo(pipe)
        self.assertEqual(self.run_inventory(ollama_root=str(pipe))["locations"]["ollama"]["reason"], "wrong_type")
        self.profile.chmod(0o755)
        loc = self.run_inventory()["locations"]
        self.assertEqual(loc["foundation"]["reason"], "not_private")
        self.assertEqual(loc["database"]["reason"], "parent_unavailable")
        self.profile.chmod(0o700)
        self.models.chmod(0o000)
        try:
            if os.geteuid() != 0:
                self.assertEqual(self.run_inventory(ollama_root=str(self.models))["locations"]["ollama"]["status"], "blocked")
            with mock.patch("os.access", return_value=False):
                self.assertEqual(self.run_inventory()["locations"]["foundation"]["reason"], "permission_denied")
        finally:
            self.models.chmod(0o700)

    def test_disconnected_mount_never_treated_as_ssd(self):
        mount = self.root / "mount"
        mount.mkdir()
        with mock.patch("nexus.storage_inventory.inspect_volume", return_value={"status": "disconnected"}), \
                mock.patch("nexus.storage_inventory.pin_volume", side_effect=AssertionError("pin absent volume")):
            result = self.run_inventory(library_mount=str(mount), library_uuid="test-uuid")
        self.assertEqual(result["locations"]["library"]["status"], "disconnected")
        self.assertNotIn("device", result["locations"]["library"])
        self.assertEqual(result["locations"]["library"]["expected_uuid"], "test-uuid")
        alias = self.root / "mount-alias"
        alias.symlink_to(mount)
        with mock.patch("nexus.storage_inventory.inspect_volume", side_effect=AssertionError("invalid input")):
            self.assertEqual(self.run_inventory(library_mount=str(mount))["locations"]["library"]["status"], "blocked")
            self.assertEqual(self.run_inventory(library_mount=str(alias), library_uuid="test-uuid")
                             ["locations"]["library"]["status"], "blocked")

    def test_volume_pinned_and_identity_mismatch(self):
        @contextmanager
        def pin(path):
            fd = os.open(path, os.O_PATH | os.O_DIRECTORY)
            try:
                yield fd
            finally:
                os.close(fd)
        with mock.patch("nexus.storage_inventory.inspect_volume", return_value={"status": "available"}):
            with mock.patch("nexus.storage_inventory.pin_volume", side_effect=lambda *_: pin(self.models)):
                self.assertTrue(self.run_inventory(library_mount=str(self.models), library_uuid="test-uuid")
                                ["locations"]["library"]["volume_identity_observed"])
            with mock.patch("nexus.storage_inventory.pin_volume", side_effect=lambda *_: pin(self.profile)):
                self.assertEqual(self.run_inventory(library_mount=str(self.models), library_uuid="test-uuid")
                                 ["locations"]["library"]["status"], "blocked")

    def test_managed_claims_are_not_authority_and_missing_vars_no_fallback(self):
        release = "a"*40
        private = self.root / "managed" / "state" / release / "nexus" / "foundation"
        private.mkdir(parents=True, mode=0o700)
        security = self.root / "security"
        security.mkdir(mode=0o700)
        db = security / "guardian.db"
        db.write_bytes(b"unvalidated fixture")
        db.chmod(0o600)
        result = inventory(foundation_root=str(private), env={})
        self.assertEqual(result["profile"], "managed_claim")
        self.assertEqual(result["locations"]["guardian_db"]["status"], "blocked")
        self.assertEqual(result["domains"]["guardian"]["location"], "guardian_db")
        result = inventory(foundation_root=str(private), env={"NEXUS_MANAGED_RELEASE": release,
                            "NEXUS_GUARDIAN_ROOT": str(security)})
        self.assertEqual(result["locations"]["guardian_db"]["status"], "observed")
        self.assertFalse(result["domains"]["guardian"]["authority_verified"])
        result = inventory(foundation_root=str(private), env={"NEXUS_MANAGED_RELEASE": release,
                            "NEXUS_GUARDIAN_ROOT": str(self.profile)})
        self.assertEqual(result["locations"]["security"]["status"], "blocked")

    def test_overlap_blocks_profile_and_child_and_models(self):
        result = self.run_inventory(ollama_root=str(self.profile), gguf_root=str(self.models),
                                    workspace_root=str(self.models / "sub"))
        self.assertIn(["foundation", "ollama"], result["conflicts"])
        self.assertIn(["gguf", "workspaces"], result["conflicts"])
        self.assertEqual(result["locations"]["database"]["status"], "blocked")

    def test_profile_replacement_between_root_and_child_observations(self):
        import nexus.storage_inventory as module
        real = module._observe
        def replace_after_root(path, **kwargs):
            result = real(path, **kwargs)
            if path == self.profile:
                self.profile.rename(self.root / "original")
                self.profile.mkdir(mode=0o700)
                (self.profile / "nexus.db").write_bytes(b"replacement")
                (self.profile / "nexus.db").chmod(0o600)
            return result
        with mock.patch.object(module, "_observe", side_effect=replace_after_root):
            result = self.run_inventory()
        self.assertEqual(result["locations"]["database"]["reason"], "parent_identity_changed")

    def test_identity_drift_denied_and_budget_failure(self):
        import nexus.storage_inventory as module
        real = module._walk
        count = 0
        def changing(path, check):
            nonlocal count
            fd, chain = real(path, check)
            count += 1
            return fd, chain if count % 2 else (*chain[:-1], (0, 0, 0))
        with mock.patch.object(module, "_walk", side_effect=changing):
            self.assertEqual(self.run_inventory()["locations"]["foundation"]["reason"], "identity_changed")
        with mock.patch.object(module, "monotonic", side_effect=[0, 6]):
            with self.assertRaises(InventoryDeadline):
                self.run_inventory()

    def test_cli_read_only_summary(self):
        import json
        script = Path(__file__).resolve().parents[3] / "scripts/inventory_nexus_storage.py"
        result = subprocess.run([sys.executable, str(script), "--foundation-root",
                                 str(self.profile), "--ollama-root", str(self.models)],
                                env={"PATH": os.environ.get("PATH", "")}, capture_output=True,
                                text=True, timeout=10, check=True)
        self.assertTrue(json.loads(result.stdout)["metadata_only"])
        self.assertEqual(result.stderr, "")
