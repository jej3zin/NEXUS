from contextlib import closing
import hashlib
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from nexus.database_backup import copy_database
from nexus.local_update_policy import Candidate
from nexus.local_update_release import selected
from nexus.local_update_state import DATABASE, prepare_state, bootstrap_state
from nexus.schema import initialize_schema

CANDIDATE = Candidate("a" * 40, "b" * 40)
JOURNAL = DATABASE + "-journal"
CONFIG = "nexus/foundation/note.txt"

WRITER = """
import os
import sqlite3
import sys
db = sqlite3.connect(sys.argv[1])
db.execute('PRAGMA journal_mode=DELETE')
db.execute('PRAGMA synchronous=FULL')
db.execute('PRAGMA cache_size=4')
db.execute('CREATE TABLE fixture (id INTEGER PRIMARY KEY, value BLOB)')
db.executemany('INSERT INTO fixture VALUES (?, ?)',
               [(i, b'a' * 4096) for i in range(100)])
db.commit()
db.execute('BEGIN IMMEDIATE')
db.execute('UPDATE fixture SET value = ?', (b'b' * 4096,))
# Dirty pages spill to the main file and the native rollback journal is hot.
os._exit(73)
"""


class InterruptedSQLiteRecoveryTests(unittest.TestCase):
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
        database = source / DATABASE
        initialize_schema(database)
        result = subprocess.run([sys.executable, "-c", WRITER, str(database)],
                                timeout=15, check=False)
        self.assertEqual(result.returncode, 73)
        journal = source / JOURNAL
        database.chmod(0o600)
        journal.chmod(0o600)
        # Require an actual hot rollback journal, not an empty/PERSIST sidecar.
        self.assertGreater(journal.stat().st_size, 512)
        self.assertEqual(journal.read_bytes()[:8], bytes.fromhex("d9d505f920a163d7"))
        self.assertTrue(b"b" * 512 in database.read_bytes(), "Dirty pages did not spill")
        config = source / CONFIG
        config.write_text("original")
        config.chmod(0o600)
        return root, source

    def fingerprints(self, source):
        return {name: hashlib.sha256((source / name).read_bytes()).hexdigest()
                for name in (DATABASE, JOURNAL, CONFIG)}

    def assert_committed_only(self, database):
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM fixture").fetchone(), (100,))
            self.assertEqual(db.execute("SELECT DISTINCT value FROM fixture").fetchall(),
                             [(b"a" * 4096,)])
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_read_only_backup_refuses_hot_journal_without_mutating_source(self):
        with TemporaryDirectory() as directory:
            _, source = self.fixture(directory)
            before = self.fingerprints(source)
            destination = Path(directory) / "snapshot.db"
            with self.assertRaises(sqlite3.OperationalError) as caught:
                copy_database(source / DATABASE, destination)
            self.assertEqual(caught.exception.sqlite_errorcode & 0xFF, sqlite3.SQLITE_READONLY)
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(directory).glob(".nexus-snapshot-*")), [])
            self.assertEqual(self.fingerprints(source), before)

    def test_managed_prepare_fails_closed_and_keeps_current_release(self):
        with TemporaryDirectory() as directory:
            root, source = self.fixture(directory)
            before = self.fingerprints(source)
            with self.assertRaises(sqlite3.OperationalError) as caught:
                prepare_state(root, CANDIDATE, config_paths=(CONFIG,))
            self.assertEqual(caught.exception.sqlite_errorcode & 0xFF, sqlite3.SQLITE_READONLY)
            self.assertEqual(selected(root), CANDIDATE.base_sha)
            self.assertFalse((root / "state" / CANDIDATE.head_sha).exists())
            self.assertEqual(list((root / "backups").iterdir()), [])
            self.assertEqual(self.fingerprints(source), before)

    def test_disposable_recovery_preserves_committed_data_and_original(self):
        with TemporaryDirectory() as directory:
            root, source = self.fixture(directory)
            before = self.fingerprints(source)
            # Only copy the already-quiesced synthetic fixture into an isolated
            # directory. Never force recovery on the managed source.
            disposable = Path(directory) / "quiesced-copy"
            shutil.copytree(source, disposable)
            with closing(sqlite3.connect(disposable / DATABASE)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM fixture").fetchone(), (100,))
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertFalse((disposable / JOURNAL).exists())
            self.assert_committed_only(disposable / DATABASE)
            # Exercise the normal managed bootstrap from this reviewed copy.
            separate = Path(directory) / "isolated" / "managed"
            separate.mkdir(mode=0o700, parents=True)
            result = bootstrap_state(separate, disposable, CANDIDATE.head_sha,
                                     config_paths=(CONFIG,))
            target = result["state"]
            self.assert_committed_only(target / DATABASE)
            self.assertEqual((target / CONFIG).read_text(), "original")
            self.assertFalse((target / JOURNAL).exists())
            self.assertFalse((separate / "current").exists())
            self.assertTrue((separate / "backups" / (result["backup"] + ".json")).is_file())
            self.assertEqual(selected(root), CANDIDATE.base_sha)
            self.assertEqual(self.fingerprints(source), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
