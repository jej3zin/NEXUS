from contextlib import contextmanager, closing
import hashlib
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_storage as storage
from nexus.library_acquisition_state import Event, State
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

ID = "a" * 32
OTHER = "b" * 32
SOURCE = hashlib.sha256(b"test source").hexdigest()
POLICY = hashlib.sha256(b"test policy").hexdigest()
UUID = "test-volume"
STOP = lambda: False


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db_dir = self.root / "db"
        self.db_dir.mkdir(mode=0o700)
        self.volume = self.root / "volume"
        self.volume.mkdir(mode=0o700)
        self.partial_dir = self.volume / "partial"
        self.partial_dir.mkdir(mode=0o700)
        self.path = self.db_dir / "queue.sqlite"
        self.db = sqlite3.connect(self.path, timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.db_fd = os.open(self.db_dir, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.db_fd)
        self.guardian = RuntimeGuardian(self.root / "guardian.sqlite",
            Policy(allowed=frozenset({gates.ENQUEUE, gates.CONTROL, gates.RECOVER,
                storage.STORAGE, "guardian.stop", "guardian.resume"})))
        # Only physical-volume discovery is substituted. Directory handles,
        # mount IDs, reads/writes, hashes, fsync, SQLite and Guardian are real.
        @contextmanager
        def pin(uuid, mountpoint):
            if uuid != UUID or mountpoint != str(self.volume):
                raise RuntimeError("Fixture volume mismatch")
            fd = os.open(self.volume, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                yield fd
            finally:
                os.close(fd)
        for name, replacement in (
                ("pin_volume", pin),
                ("mount_id_matches", lambda fd, path: path == self.volume),
                ("inspect_volume", lambda uuid, path: {"status": "available"})):
            patcher = patch.object(storage, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.start(ID)

    def start(self, request_id, budget=4096):
        gates.guarded_enqueue(self.guardian, self.db, request_id, queue.Protocol.HTTPS,
                              SOURCE, POLICY, budget, cancelled=STOP)
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db, request_id, 0, Event.START)
        self.db.commit()

    def append(self, *, request_id=ID, revision=1, expected_offset=0, data=b"abc", **kwargs):
        options = dict(uuid=UUID, mountpoint=str(self.volume), relative_dir="partial",
                       reserve_bytes=0, cancelled=STOP)
        options.update(kwargs)
        return storage.guarded_append(self.guardian, self.db, self.db_fd, request_id,
            revision, expected_offset=expected_offset, data=data, **options)

    def file(self, request_id=ID):
        return self.partial_dir / (request_id + ".partial")

    def receipt(self, request_id=ID):
        return storage._read_checkpoint(self.db, request_id)

    def test_restart_exact_prefix_and_guardian_audit(self):
        first = self.append()
        self.assertEqual(first.size, 3)
        self.assertEqual(first.sha256, hashlib.sha256(b"abc").hexdigest())
        self.db.close()
        self.db = sqlite3.connect(self.path, timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.assertEqual(self.receipt(), first)
        second = self.append(expected_offset=3, data=b"def")
        self.assertEqual(second.sha256, hashlib.sha256(b"abcdef").hexdigest())
        self.assertEqual(self.file().read_bytes(), b"abcdef")
        self.assertEqual(second.file_inode, first.file_inode)
        self.assertEqual(self.receipt(), second)
        self.assertTrue(self.guardian.audit(action=storage.STORAGE))
        self.assertEqual(queue._get(self.db, ID).state, State.TRANSFERRING)

    def test_wrong_offset_chunk_and_job_budget_no_writes(self):
        for kwargs in ({"expected_offset": 1}, {"data": b"x"*4097},
                       {"data": b"x"*(storage.MAX_CHUNK+1)}, {"revision": 0},
                       {"reserve_bytes": True}):
            with self.subTest(keys=tuple(kwargs)):
                with self.assertRaises((ValueError, PermissionError)):
                    self.append(**kwargs)
        self.assertFalse(self.file().exists())
        self.assertIsNone(self.receipt())

    def test_unavailable_wrong_volume_or_mount_no_writes(self):
        with patch.object(storage, "mount_id_matches", return_value=False):
            with self.assertRaises(PermissionError):
                self.append()
        with patch.object(storage, "inspect_volume", return_value={"status": "blocked"}):
            with self.assertRaises(PermissionError):
                self.append()
        with self.assertRaises(RuntimeError):
            self.append(uuid="other")
        self.assertFalse(self.file().exists())

    def test_traversal_symlink_and_missing_dir(self):
        for name in ("../db", "/partial", "partial/../db", "partial//nested"):
            with self.assertRaises(ValueError):
                self.append(relative_dir=name)
        (self.volume / "link").symlink_to(self.partial_dir, target_is_directory=True)
        for name in ("link", "missing"):
            with self.assertRaises(OSError):
                self.append(relative_dir=name)
        self.assertFalse(self.file().exists())

    def test_unsafe_directory_no_mutation(self):
        self.partial_dir.chmod(0o755)
        with self.assertRaises(PermissionError):
            self.append()
        self.assertFalse(self.file().exists())

    def test_orphan_and_symlink_never_overwritten(self):
        target = self.root / "target"
        target.write_bytes(b"original")
        self.file().symlink_to(target)
        with self.assertRaises(FileExistsError):
            self.append()
        self.assertEqual(target.read_bytes(), b"original")
        self.file().unlink()
        self.file().write_bytes(b"orphan")
        with self.assertRaises(FileExistsError):
            self.append()
        self.assertEqual(self.file().read_bytes(), b"orphan")
        self.assertIsNone(self.receipt())

    def test_replaced_file_and_changed_contents_refused(self):
        first = self.append()
        self.file().write_bytes(b"bad")
        with self.assertRaises(PermissionError):
            self.append(expected_offset=3)
        self.assertEqual(self.receipt(), first)
        replaced = self.partial_dir / "replace"
        replaced.write_bytes(b"abc")
        replaced.chmod(0o600)
        replaced.replace(self.file())
        with self.assertRaises(PermissionError):
            self.append(expected_offset=3)

    def test_wrong_digest_refused_even_if_stamp_matches(self):
        self.append()
        self.db.execute("UPDATE acquisition_partials SET sha256=? WHERE request_id=?", ("0"*64, ID))
        self.db.commit()
        with self.assertRaises(PermissionError):
            self.append(expected_offset=3)
        self.assertEqual(self.file().read_bytes(), b"abc")

    def test_checkpoints_bound_to_private_directory(self):
        self.append()
        other = self.volume / "other"
        other.mkdir(mode=0o700)
        with self.assertRaises(PermissionError):
            self.append(expected_offset=3, relative_dir="other")
        self.assertEqual(list(other.iterdir()), [])

    def test_capacity_floor_and_other_partial_reservation(self):
        capacity = SimpleNamespace(f_frsize=1, f_bavail=5000, f_blocks=10000, f_flag=0)
        with patch.object(storage.os, "fstatvfs", return_value=capacity):
            with self.assertRaises(OSError):
                self.append(reserve_bytes=1000)
            self.append()
            self.start(OTHER)
            with self.assertRaises(OSError):
                self.append(request_id=OTHER)
        self.assertFalse(self.file(OTHER).exists())

    def test_readonly_capacity_refused(self):
        capacity = SimpleNamespace(f_frsize=4096, f_bavail=1000, f_blocks=1000,
                                   f_flag=os.ST_RDONLY)
        with patch.object(storage.os, "fstatvfs", return_value=capacity):
            with self.assertRaises(OSError):
                self.append()
        self.assertFalse(self.file().exists())

    def test_guardian_revocation_during_write_retains_uncheckpointed_tail(self):
        original = os.pwrite
        def revoke(fd, data, offset):
            written = original(fd, data, offset)
            self.guardian.set_stopped(True)
            return written
        with patch.object(storage.os, "pwrite", side_effect=revoke):
            with self.assertRaises(InterruptedError):
                self.append()
        self.assertEqual(self.file().read_bytes(), b"abc")
        self.assertIsNone(self.receipt())
        self.guardian.set_stopped(False)
        with self.assertRaises(FileExistsError):
            self.append()

    def test_revoked_existing_write_refuses_unmatched_tail(self):
        first = self.append()
        original = os.pwrite
        def revoke(fd, data, offset):
            written = original(fd, data, offset)
            self.guardian.set_stopped(True)
            return written
        with patch.object(storage.os, "pwrite", side_effect=revoke):
            with self.assertRaises(InterruptedError):
                self.append(expected_offset=3, data=b"def")
        self.assertEqual(self.receipt(), first)
        self.guardian.set_stopped(False)
        with self.assertRaises(PermissionError):
            self.append(expected_offset=3)
        self.assertEqual(self.file().read_bytes(), b"abcdef")

    def test_write_readback_mismatch_never_publishes(self):
        original = os.pwrite
        with patch.object(storage.os, "pwrite",
                          side_effect=lambda fd, data, offset: original(fd, b"!"*len(data), offset)):
            with self.assertRaises(PermissionError):
                self.append()
        self.assertEqual(self.file().read_bytes(), b"!!!")
        self.assertIsNone(self.receipt())

    def test_directory_replaced_during_write_retains_original(self):
        original = os.pwrite
        moved = self.volume / "moved"
        def replace(fd, data, offset):
            written = original(fd, data, offset)
            self.partial_dir.rename(moved)
            self.partial_dir.mkdir(mode=0o700)
            return written
        with patch.object(storage.os, "pwrite", side_effect=replace):
            with self.assertRaises(PermissionError):
                self.append()
        self.assertEqual((moved / self.file().name).read_bytes(), b"abc")
        self.assertEqual(list(self.partial_dir.iterdir()), [])
        self.assertIsNone(self.receipt())

    def test_nondurable_sqlite_settings_refused(self):
        self.db.execute("PRAGMA synchronous=OFF")
        with self.assertRaises(RuntimeError):
            self.append()
        self.assertFalse(self.file().exists())

    def test_guardian_denial_and_cancel_before_create(self):
        denied = RuntimeGuardian(self.root / "denied.sqlite", Policy())
        with self.assertRaises(PermissionError):
            storage.guarded_append(denied, self.db, self.db_fd, ID, 1, uuid=UUID,
                mountpoint=str(self.volume), relative_dir="partial",
                expected_offset=0, data=b"x", reserve_bytes=0, cancelled=STOP)
        with self.assertRaises(InterruptedError):
            self.append(cancelled=lambda: True)
        self.assertFalse(self.file().exists())

    def test_worker_contention(self):
        with worker_lease(self.db_fd):
            with self.assertRaises(WorkerBusy):
                self.append()
        fd = os.open(self.partial_dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with worker_lease(fd):
                with self.assertRaises(WorkerBusy):
                    self.append()
        finally:
            os.close(fd)
        self.assertFalse(self.file().exists())

    def test_r2_schema_migration_preserves_queue_and_history(self):
        with closing(sqlite3.connect(":memory:", timeout=.15)) as db:
            for sql in queue._SCHEMA_V1.values():
                db.execute(sql)
            db.execute(f"PRAGMA application_id={queue._APPLICATION_ID}")
            db.execute("PRAGMA user_version=1")
            db.execute("INSERT INTO acquisition_jobs VALUES(1,?,?,?,?,?,'paused',1)",
                       (OTHER, "https", SOURCE, POLICY, 10))
            db.execute("INSERT INTO acquisition_history VALUES(?,?,?,?,?)",
                       (OTHER, 1, "queued", "pause", "paused"))
            db.commit()
            queue.initialize(db)
            queue.initialize(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(queue._get(db, OTHER).state, State.PAUSED)
            self.assertEqual(db.execute("SELECT count(*) FROM acquisition_history").fetchone()[0], 1)
            self.assertIsNone(storage._read_checkpoint(db, OTHER))


if __name__ == "__main__":
    unittest.main()
