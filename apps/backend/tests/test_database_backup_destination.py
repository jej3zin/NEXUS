from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from nexus.database_backup import copy_database
from nexus.local_update_backup import recover_database, snapshot_database
from nexus.schema import initialize_schema

class RecoveryNamespaceTests(unittest.TestCase):
    def fixture(self, parent):
        source = parent / "source.db"
        initialize_schema(source)
        with closing(sqlite3.connect(source)) as db, db:
            db.execute("CREATE TABLE fixture (value TEXT)")
            db.execute("INSERT INTO fixture VALUES ('preserved')")
        return source

    def test_existing_sidecars(self):
        for suffix in ("-wal", "-shm", "-journal"):
            with self.subTest(suffix=suffix), TemporaryDirectory() as temp:
                parent = Path(temp)
                source = self.fixture(parent)
                dest = parent / "backup.db"
                sidecar = dest.with_name(dest.name + suffix)
                sidecar.write_bytes(b"orphan")
                with self.assertRaises(FileExistsError):
                    copy_database(source, dest)
                self.assertFalse(dest.exists())
                self.assertEqual(sidecar.read_bytes(), b"orphan")

    def test_dangling_sidecar(self):
        with TemporaryDirectory() as temp:
            parent = Path(temp)
            source = self.fixture(parent)
            dest = parent / "backup.db"
            link = dest.with_name(dest.name + "-wal")
            link.symlink_to(parent / "absent")
            with self.assertRaises(FileExistsError):
                copy_database(source, dest)
            self.assertFalse(dest.exists())
            self.assertTrue(link.is_symlink())

    def test_publication_sidecar(self):
        with TemporaryDirectory() as temp:
            parent = Path(temp)
            source = self.fixture(parent)
            dest = parent / "backup.db"
            sidecar = dest.with_name(dest.name + "-wal")
            @contextmanager
            def publication():
                sidecar.write_bytes(b"orphan")
                yield
            with self.assertRaises(FileExistsError):
                copy_database(source, dest, publication=publication)
            self.assertFalse(dest.exists())
            self.assertEqual(sidecar.read_bytes(), b"orphan")

    def test_recovery_sidecar(self):
        with TemporaryDirectory() as temp:
            parent = Path(temp)
            source = self.fixture(parent)
            snapshot = parent / "snapshot.db"
            digest = snapshot_database(source, snapshot)
            dest = parent / "restored.db"
            sidecar = dest.with_name(dest.name + "-journal")
            sidecar.write_bytes(b"orphan")
            with self.assertRaises(FileExistsError):
                recover_database(snapshot, dest, digest)
            self.assertFalse(dest.exists())
            self.assertEqual(sidecar.read_bytes(), b"orphan")

    def test_normal_snapshot_restore(self):
        with TemporaryDirectory() as temp:
            parent = Path(temp)
            source = self.fixture(parent)
            snapshot = parent / "snapshot.db"
            digest = snapshot_database(source, snapshot)
            dest = parent / "restored.db"
            recover_database(snapshot, dest, digest)
            with closing(sqlite3.connect(dest)) as db:
                self.assertEqual(db.execute("SELECT value FROM fixture").fetchone(), ("preserved",))
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

if __name__ == "__main__":
    unittest.main(verbosity=2)
