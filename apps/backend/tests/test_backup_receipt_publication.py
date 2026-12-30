from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nexus import local_update_state as state
from nexus.local_update_policy import Candidate
from nexus.local_update_release import selected
from nexus.local_update_recovery import recover_bundle
from nexus.schema import initialize_schema

CANDIDATE = Candidate("a" * 40, "b" * 40)
CONFIG = "nexus/foundation/note.txt"


class BackupReceiptPublicationTests(unittest.TestCase):
    def fixture(self, directory):
        root = Path(directory) / "managed"
        root.mkdir(mode=0o700)
        (root / "releases" / CANDIDATE.base_sha).mkdir(mode=0o700, parents=True)
        (root / "releases" / CANDIDATE.head_sha).mkdir(mode=0o700)
        (root / "current").symlink_to("releases/" + CANDIDATE.base_sha)
        (root / "state").mkdir(mode=0o700)
        source = root / "state" / CANDIDATE.base_sha
        for path in (source, source / "nexus", source / "nexus/foundation"):
            path.mkdir(mode=0o700)
        db_path = source / state.DATABASE
        initialize_schema(db_path)
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("CREATE TABLE fixture (value TEXT)")
            db.execute("INSERT INTO fixture VALUES ('preserved')")
        db_path.chmod(0o600)
        config = source / CONFIG
        config.write_text("original")
        config.chmod(0o600)
        return root, source

    def assert_unpublished(self, root, source):
        self.assertFalse((root / "state" / CANDIDATE.head_sha).exists())
        self.assertEqual(selected(root), CANDIDATE.base_sha)
        self.assertEqual((source / CONFIG).read_text(), "original")
        backups = root / "backups"
        self.assertEqual(list(backups.glob("*.json")), [])
        bundles = [p for p in backups.iterdir() if p.is_dir() and not p.name.startswith(".")]
        self.assertEqual(len(bundles), 1)
        self.assertTrue((bundles[0] / "bundle.json").is_file())
        return backups

    def test_partial_write_failure_keeps_only_unreceipted_bundle(self):
        with TemporaryDirectory() as directory:
            root, source = self.fixture(directory)

            def partial_write(_doc, stream, **_kwargs):
                stream.write('{"base_sha":')
                stream.flush()
                raise OSError("injected receipt write failure")

            with patch.object(state.json, "dump", side_effect=partial_write):
                with self.assertRaisesRegex(OSError, "injected receipt write failure"):
                    state.prepare_state(root, CANDIDATE, config_paths=(CONFIG,))
            backups = self.assert_unpublished(root, source)
            self.assertEqual(list(backups.glob(".receipt-*")), [])

    def test_process_exit_during_write_never_exposes_final_receipt(self):
        with TemporaryDirectory() as directory:
            root, source = self.fixture(directory)
            script = """
import os
from pathlib import Path
import sys
from nexus import local_update_state as state
from nexus.local_update_policy import Candidate
def interrupted(_doc, stream, **_kwargs):
    stream.write('{"base_sha":')
    stream.flush()
    os.fsync(stream.fileno())
    os._exit(73)
state.json.dump = interrupted
state.prepare_state(Path(sys.argv[1]), Candidate('a' * 40, 'b' * 40),
                    config_paths=('nexus/foundation/note.txt',))
"""
            env = dict(os.environ, PYTHONPATH=str(Path(state.__file__).resolve().parent.parent))
            child = subprocess.run([sys.executable, "-c", script, str(root)],
                                   env=env, timeout=15, check=False)
            self.assertEqual(child.returncode, 73)
            self.assert_unpublished(root, source)

    def test_existing_receipt_is_never_replaced(self):
        with TemporaryDirectory() as directory:
            root, source = self.fixture(directory)
            backups = root / "backups"
            backups.mkdir(mode=0o700)
            name = CANDIDATE.base_sha + "-" + CANDIDATE.head_sha + "-" + "f" * 32
            receipt = backups / (name + ".json")
            receipt.write_text("existing")
            with patch.object(state.uuid, "uuid4", return_value=SimpleNamespace(hex="f" * 32)):
                with self.assertRaises(FileExistsError):
                    state.prepare_state(root, CANDIDATE, config_paths=(CONFIG,))
            self.assertEqual(receipt.read_text(), "existing")
            self.assertFalse((root / "state" / CANDIDATE.head_sha).exists())
            self.assertEqual(selected(root), CANDIDATE.base_sha)
            self.assertEqual((source / CONFIG).read_text(), "original")

    def test_directory_sync_failure_blocks_state_publication(self):
        with TemporaryDirectory() as directory:
            root, source = self.fixture(directory)
            original_sync = state._sync

            def fail_backup_sync(path):
                if path == root / "backups":
                    raise OSError("injected receipt directory sync failure")
                original_sync(path)

            with patch.object(state, "_sync", side_effect=fail_backup_sync):
                with self.assertRaisesRegex(OSError, "injected receipt directory sync failure"):
                    state.prepare_state(root, CANDIDATE, config_paths=(CONFIG,))
            self.assertFalse((root / "state" / CANDIDATE.head_sha).exists())
            self.assertEqual(selected(root), CANDIDATE.base_sha)
            self.assertEqual((source / CONFIG).read_text(), "original")

    def test_success_receipt_verifies_bundle_and_restores_data(self):
        with TemporaryDirectory() as directory:
            root, source = self.fixture(directory)
            result = state.prepare_state(root, CANDIDATE, config_paths=(CONFIG,))
            bundle = root / "backups" / result["backup"]
            receipt = bundle.with_suffix(".json")
            info = receipt.stat()
            self.assertEqual(info.st_mode & 0o777, 0o600)
            self.assertEqual(info.st_nlink, 1)
            doc = json.loads(receipt.read_text())
            self.assertEqual(doc["base_sha"], CANDIDATE.base_sha)
            self.assertEqual(doc["head_sha"], CANDIDATE.head_sha)
            self.assertEqual(doc["config_paths"], [CONFIG])
            digest = hashlib.sha256((bundle / "bundle.json").read_bytes()).hexdigest()
            self.assertEqual(doc["bundle_sha256"], digest)
            self.assertEqual(result["bundle_sha256"], digest)
            restored = Path(directory) / "restored"
            recover_bundle(bundle, restored, doc["bundle_sha256"])
            with closing(sqlite3.connect(restored / "database.sqlite")) as db:
                self.assertEqual(db.execute("SELECT value FROM fixture").fetchone(), ("preserved",))
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual((restored / "config" / CONFIG).read_text(), "original")
            self.assertEqual(selected(root), CANDIDATE.base_sha)
            self.assertEqual((source / CONFIG).read_text(), "original")
            self.assertEqual(list((root / "backups").glob(".receipt-*")), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
