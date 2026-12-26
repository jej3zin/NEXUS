"""R3 synthetic bytes, real SQLite/Guardian/FDs; substitute volume discovery only."""
from contextlib import contextmanager
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import time
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_catalog as catalog
from nexus import library_seeding_guardian as gates
from nexus import library_seeding_match as match
from nexus import library_seeding_queue as queue
from nexus.library_inventory import InventoryEntry
from nexus.library_seeding_state import State, Event
from nexus.library_acquisition_torrent import BLOCK, parse_fixture

UUID = "test-volume"
ID = "a"*32
STOP = lambda: False
DATA = bytes(range(256))*128 + b"tail"
PATH = b"Library/Approved/nested/existing.bin"
ALLOWED = frozenset({gates.PLAN, gates.READ, gates.CONTROL, match.LOOKUP, match.MATCH,
                     "guardian.stop", "guardian.resume"})


def sha(data):
    return hashlib.sha256(data).hexdigest()


def metadata(data=DATA, *, pieces=None):
    if pieces is None:
        pieces = b"".join(hashlib.sha1(data[i:i+BLOCK]).digest()
                          for i in range(0, len(data), BLOCK))
    return (b"d4:infod6:lengthi"+str(len(data)).encode()+b"e4:name12:renamed-file"
            b"12:piece lengthi16384e6:pieces"+str(len(pieces)).encode()+b":"+pieces+b"ee")


class MatchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "volume"
        self.file = self.source / os.fsdecode(PATH)
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(DATA)
        self.scope = match.Scope(UUID, str(self.source), b"Library/Approved")
        self.db = self.connect("plans.sqlite")
        queue.initialize(self.db)
        self.catalog = self.connect("catalog.sqlite")
        catalog.initialize(self.catalog)
        self.guardian = self.guard("guardian.sqlite")
        self.record(PATH)
        self.meta = metadata()
        self.intent = queue.Intent(ID, sha(DATA), sha(self.meta), sha(b"rights"),
            sha(b"policy"), sha(b"audience"), len(DATA), 65536, 32768, 30, 1, int(time())+300)

        # Only physical volume discovery substituted. All child descriptors,
        # Linux mount IDs, inode stamps and actual file bytes are exercised.
        @contextmanager
        def pin(uuid, mountpoint):
            self.assertEqual((uuid, mountpoint), (UUID, str(self.source)))
            fd = os.open(self.source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                yield fd
            finally:
                os.close(fd)
        for name, value in (("pin_volume", pin), ("mount_id_matches", lambda fd, path: path == self.source)):
            p = patch.object(match, name, value)
            p.start()
            self.addCleanup(p.stop)

    def connect(self, name):
        db = sqlite3.connect(self.root / name, timeout=.1)
        self.addCleanup(db.close)
        return db

    def guard(self, name, allowed=ALLOWED):
        return RuntimeGuardian(self.root / name, Policy(allowed, frozenset({gates.REDISTRIBUTION})))

    def record(self, path, *, uuid=UUID, digest=None):
        info = (self.source / os.fsdecode(path)).lstat()
        entry = InventoryEntry(path, len(DATA), info.st_mtime_ns, info.st_ino, info.st_ctime_ns)
        with self.catalog:
            self.catalog.execute("BEGIN IMMEDIATE")
            catalog.record_observation(self.catalog, uuid, entry, sha256=digest or sha(DATA))

    def enqueue(self, intent=None):
        intent = intent or self.intent
        return gates.guarded_enqueue(self.guardian, self.db, intent,
            approval=self.guardian.approve(gates.REDISTRIBUTION, intent.scope()), cancelled=STOP)

    def find(self, guardian=None, **kwargs):
        return match.guarded_find_candidates(guardian or self.guardian, self.db, self.catalog,
            ID, 0, self.scope, cancelled=STOP, **kwargs)

    def verify(self, path=PATH, meta=None, guardian=None, cancelled=STOP):
        return match.guarded_match_candidate(guardian or self.guardian, self.db, self.catalog,
            ID, 0, self.scope, relative_path=path, metainfo=self.meta if meta is None else meta,
            cancelled=cancelled)

    def test_exact_match_even_when_name_differs_without_authorization(self):
        self.enqueue()
        before = tuple(self.db.iterdump()), tuple(self.catalog.iterdump())
        with patch.object(match, "pin_volume", side_effect=AssertionError("Discovery opened file")):
            self.assertEqual(tuple(c.relative_path for c in self.find()), (PATH,))
        result = self.verify()
        self.assertEqual((result.content_sha256, result.content_bytes, result.pieces),
                         (sha(DATA), len(DATA), 3))
        self.assertEqual(result.info_hash, parse_fixture(self.meta).info_hash.hex())
        self.assertEqual(result.intent_scope, self.intent.scope())
        self.assertFalse(result.eligible_for_upload)
        self.assertEqual(before, (tuple(self.db.iterdump()), tuple(self.catalog.iterdump())))
        self.assertEqual(self.file.read_bytes(), DATA)
        self.assertEqual(queue._get(self.db, ID).state, State.PROPOSED)
        self.assertNotIn(os.fsdecode(PATH), repr(result))

    def test_discovery_scoped_and_bounded(self):
        self.enqueue()
        for name in (b"Library/Approved-extra/a", b"Security/Quarantine/a", b"Seeding/Original/x/a"):
            file = self.source / os.fsdecode(name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(DATA)
            self.record(name)
        self.record(PATH, uuid="other-volume")
        self.assertEqual(len(self.find()), 1)
        for i in range(match.MAX_CANDIDATES):
            name = b"Library/Approved/"+str(i).encode()
            (self.source / os.fsdecode(name)).write_bytes(DATA)
            self.record(name)
        with self.assertRaises(RuntimeError):
            self.find()

    def test_wrong_metainfo_unsupported_layout_and_wrong_piece(self):
        bad = metadata(pieces=b"x"*60)
        self.enqueue(replace(self.intent, metainfo_sha256=sha(bad)))
        with patch.object(match, "pin_volume", side_effect=AssertionError("Bad metadata opened file")):
            for invalid in (self.meta, self.meta+b"e", b"d8:announce3:abc"+self.meta[1:]):
                with self.subTest(invalid=invalid[:20]), self.assertRaises((PermissionError, ValueError)):
                    self.verify(meta=invalid)
        with self.assertRaisesRegex(ValueError, "piece mismatch"):
            self.verify(meta=bad)

    def test_wrong_full_sha256_with_valid_pieces(self):
        wrong = sha(b"other")
        self.record(PATH, digest=wrong)
        self.enqueue(replace(self.intent, content_sha256=wrong))
        with self.assertRaisesRegex(PermissionError, "SHA-256"):
            self.verify()

    def test_unsupported_multifile_even_one_entry(self):
        multi = (b"d4:infod5:filesld6:lengthi"+str(len(DATA)).encode()
                 +b"e4:pathl1:aeee4:name1:x12:piece length"
                 +self.meta.split(b"12:piece length", 1)[1])
        self.assertEqual(len(parse_fixture(multi).files), 1)
        self.enqueue(replace(self.intent, metainfo_sha256=sha(multi)))
        with patch.object(match, "pin_volume", side_effect=AssertionError("Multi-file opened")):
            with self.assertRaises(PermissionError):
                self.verify(meta=multi)

    def test_permissions_denied_before_content_open(self):
        self.enqueue()
        with patch.object(match, "pin_volume", side_effect=AssertionError("Unauthorized open")):
            for action in (gates.READ, match.LOOKUP, match.MATCH):
                with self.subTest(action=action):
                    guardian = self.guard(action+".sqlite", ALLOWED-{action})
                    with self.assertRaises(PermissionError):
                        self.verify(guardian=guardian)
                    if action != match.MATCH:
                        with self.assertRaises(PermissionError):
                            self.find(guardian)
            self.assertEqual(len(self.find(self.guard("no-match.sqlite", ALLOWED-{match.MATCH}))), 1)

    def test_stale_revision_expiry_and_cancel_before_content_open(self):
        self.enqueue()
        with patch.object(match, "pin_volume", side_effect=AssertionError("Stale plan opened file")):
            with patch.object(match, "time", return_value=self.intent.expires_at):
                with self.assertRaises(PermissionError):
                    self.verify()
            with self.assertRaises(InterruptedError):
                self.verify(cancelled=lambda: True)
            gates.guarded_control(self.guardian, self.db, ID, 0, Event.PAUSE, cancelled=STOP)
            with self.assertRaises(PermissionError):
                self.verify()

    def test_path_validation(self):
        self.enqueue()
        for root in (b"Library", b"Security/Quarantine", b"Library/Quarantine/secret",
                     b"Library/../Approved", b"Seeding/Original", b"Library//a"):
            with self.subTest(root=root), self.assertRaises(ValueError):
                replace(self.scope, root=root)
        for path in (b"Library/Approved/../a", b"Library/Approved/Quarantine/a",
                     b"Library/Approved-Other/a", b"Library/Approved/a\0x", b"/etc/passwd"):
            with self.subTest(path=path), self.assertRaises((ValueError, PermissionError)):
                self.verify(path=path)
        with self.assertRaises(ValueError):
            replace(self.scope, mountpoint="/")

    def test_changed_inode_and_symlink_fifo_hardlink_before_read(self):
        self.enqueue()
        self.file.write_bytes(b"x"*len(DATA))
        with patch.object(match.os, "pread", side_effect=AssertionError("Stale inode read")):
            with self.assertRaises(PermissionError):
                self.verify()
        self.file.unlink()
        secret = self.source / "secret.bin"
        secret.write_bytes(DATA)
        for kind in ("symlink", "fifo", "hardlink"):
            with self.subTest(kind=kind):
                if kind == "symlink":
                    self.file.symlink_to(secret)
                elif kind == "fifo":
                    os.mkfifo(self.file)
                else:
                    os.link(secret, self.file)
                self.record(PATH)
                with patch.object(match.os, "pread", side_effect=AssertionError("Unsafe inode read")):
                    with self.assertRaises(PermissionError):
                        self.verify()
                self.file.unlink()
        self.assertEqual(secret.read_bytes(), DATA)

    def test_cancel_and_revocation_during_read(self):
        self.enqueue()
        original = os.pread
        for revoke in (False, True):
            with self.subTest(revoke=revoke):
                stopped = False
                def interrupt(fd, length, offset):
                    nonlocal stopped
                    stopped = True
                    if revoke:
                        self.guardian.set_stopped(True)
                    return original(fd,length,offset)
                with patch.object(match.os, "pread", side_effect=interrupt):
                    with self.assertRaises(InterruptedError):
                        self.verify(cancelled=lambda: stopped and not revoke)
                if revoke:
                    self.guardian.set_stopped(False)
                self.assertEqual(queue._get(self.db, ID).revision, 0)

    def test_expiry_during_read(self):
        self.enqueue()
        original = os.pread
        now = self.intent.expires_at - 1
        def expire(fd, length, offset):
            nonlocal now
            now = self.intent.expires_at
            return original(fd, length, offset)
        with patch.object(match, "time", side_effect=lambda: now):
            with patch.object(match.os, "pread", side_effect=expire):
                with self.assertRaises(InterruptedError):
                    self.verify()
        self.assertEqual(queue._get(self.db, ID).revision, 0)

    def test_catalog_schema_must_be_supported_before_read(self):
        self.enqueue()
        self.catalog.execute("DROP INDEX main.catalog_content")
        with patch.object(match, "pin_volume", side_effect=AssertionError("Invalid schema read")):
            with self.assertRaises(RuntimeError):
                self.verify()

    def test_catalog_changed_during_read(self):
        self.enqueue()
        original = os.pread
        def change(fd,length,offset):
            with self.catalog:
                self.catalog.execute("UPDATE main.catalog_locations SET mtime_ns=mtime_ns+1")
            return original(fd,length,offset)
        with patch.object(match.os, "pread", side_effect=change):
            with self.assertRaisesRegex(PermissionError, "Catalog observation changed"):
                self.verify()

    def test_plan_revision_changed_during_read(self):
        self.enqueue()
        original = os.pread
        changed = False
        def change(fd,length,offset):
            nonlocal changed
            if not changed:
                changed = True
                gates.guarded_control(self.guardian, self.db, ID, 0, Event.PAUSE, cancelled=STOP)
            return original(fd,length,offset)
        with patch.object(match.os, "pread", side_effect=change):
            with self.assertRaises(PermissionError):
                self.verify()
        self.assertEqual(queue._get(self.db, ID).state, State.PAUSED)

    def test_ancestor_renamed_during_read(self):
        self.enqueue()
        original = os.pread
        moved = False
        def rename(fd,length,offset):
            nonlocal moved
            if not moved:
                moved = True
                self.file.parent.rename(self.file.parent.with_name("moved"))
                self.file.parent.mkdir()
                self.file.write_bytes(DATA)
            return original(fd,length,offset)
        with patch.object(match.os, "pread", side_effect=rename):
            with self.assertRaises(PermissionError):
                self.verify()

    def test_mount_disappears_or_foreign_mount(self):
        self.enqueue()
        with patch.object(match, "mount_id_matches", return_value=False):
            with self.assertRaises(PermissionError):
                self.verify()
        with patch.object(match, "_mount_id", side_effect=[1,2]):
            with patch.object(match.os, "pread", side_effect=AssertionError("Foreign mount read")):
                with self.assertRaises(PermissionError):
                    self.verify()

    def test_unavailable_volume_and_no_catalog_match(self):
        self.enqueue()
        with patch.object(match, "pin_volume", side_effect=RuntimeError("Unavailable")):
            with self.assertRaises(RuntimeError):
                self.verify()
        with self.catalog:
            self.catalog.execute("DELETE FROM main.catalog_locations")
        self.assertEqual(self.find(), ())
        with patch.object(match, "pin_volume", side_effect=AssertionError("Uncataloged file read")):
            with self.assertRaises(PermissionError):
                self.verify()


if __name__ == "__main__":
    unittest.main()
