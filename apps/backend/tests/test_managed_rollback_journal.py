from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from nexus.local_update_policy import Candidate
from nexus.local_update_release import selected
from nexus.local_update_state import DATABASE, inventory, prepare_state
from nexus.schema import initialize_schema

CANDIDATE = Candidate("a" * 40, "b" * 40)
JOURNAL = DATABASE + "-journal"
CONFIG = "nexus/foundation/note.txt"


class ManagedRollbackJournalTests(unittest.TestCase):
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
        db_path = source / DATABASE
        initialize_schema(db_path)
        with closing(sqlite3.connect(db_path)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=PERSIST").fetchone(), ("persist",))
            db.execute("CREATE TABLE fixture (value TEXT)")
            db.execute("INSERT INTO fixture VALUES ('old')")
            db.commit()
            db.execute("UPDATE fixture SET value='committed'")
            db.commit()
        db_path.chmod(0o600)
        journal = source / JOURNAL
        journal.chmod(0o600)
        self.assertGreater(journal.stat().st_size, 0)
        # PERSIST leaves a real non-hot rollback journal with a cleared header.
        self.assertEqual(journal.read_bytes()[:8], bytes(8))
        config = source / CONFIG
        config.write_text("preserve")
        config.chmod(0o600)
        return root, source, journal

    def test_persist_journal_not_reviewable_config(self):
        with TemporaryDirectory() as directory:
            _, source, journal = self.fixture(directory)
            before = journal.read_bytes()
            files, _ = inventory(source)
            self.assertEqual(files, {CONFIG})
            self.assertEqual(journal.read_bytes(), before)

    def test_restore_preserves_source_and_excludes_journal(self):
        with TemporaryDirectory() as directory:
            root, source, journal = self.fixture(directory)
            before = journal.read_bytes()
            result = prepare_state(root, CANDIDATE, config_paths=(CONFIG,))
            target = result["state"]
            self.assertEqual(selected(root), CANDIDATE.base_sha)
            self.assertEqual(journal.read_bytes(), before)
            self.assertFalse((target / JOURNAL).exists())
            backup = root / "backups" / result["backup"]
            self.assertFalse((backup / "config" / "files" / JOURNAL).exists())
            receipt = json.loads(backup.with_suffix(".json").read_text())
            self.assertEqual(receipt["config_paths"], [CONFIG])
            self.assertEqual((target / CONFIG).read_text(), "preserve")
            for state in (source, target):
                with closing(sqlite3.connect((state / DATABASE).as_uri() + "?mode=ro", uri=True)) as db:
                    self.assertEqual(db.execute("SELECT value FROM fixture").fetchone(), ("committed",))
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_explicit_sidecar_allowlist_is_rejected(self):
        with TemporaryDirectory() as directory:
            root, source, journal = self.fixture(directory)
            before = journal.read_bytes()
            with self.assertRaisesRegex(ValueError, "explicit review"):
                prepare_state(root, CANDIDATE, config_paths=(CONFIG, JOURNAL))
            self.assertFalse((root / "backups").exists())
            self.assertFalse((root / "state" / CANDIDATE.head_sha).exists())
            self.assertEqual(journal.read_bytes(), before)
            self.assertEqual(selected(root), CANDIDATE.base_sha)

    def test_unsafe_journal_still_rejected(self):
        with TemporaryDirectory() as directory:
            root, source, journal = self.fixture(directory)
            journal.unlink()
            journal.symlink_to(source / CONFIG)
            with self.assertRaises(PermissionError):
                prepare_state(root, CANDIDATE, config_paths=(CONFIG,))
            self.assertTrue(journal.is_symlink())
            self.assertFalse((root / "backups").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
