from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_inventory import InventoryEntry
from nexus.library_knowledge_preview import SourceClaim, preview
from nexus import library_knowledge_reader as reader

DATA = b'{"text":"synthetic fixture"}\n'
ROOT = b"Library/Documents"
NO = lambda: False
ALLOWED = frozenset({reader.READ, reader.PREVIEW, "guardian.stop", "guardian.resume"})


class ReaderTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.volume = self.folder / "volume"
        self.source = self.volume / "Library/Documents/fixture.jsonl"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(DATA)
        self.scope = reader.Scope("fixture-volume", str(self.volume), ROOT)
        self.guardian = self.guard("guardian.sqlite")
        self.claim = self.make_claim()

        @contextmanager
        def pin(uuid, mountpoint):
            self.assertEqual((uuid, mountpoint), (self.scope.uuid, self.scope.mountpoint))
            fd = os.open(mountpoint, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                yield fd
            finally:
                os.close(fd)

        # Only physical volume discovery replaced. Real descriptor traversal,
        # mount-ID comparisons, O_PATH and pread exercised.
        for name, value in (
            ("pin_volume", pin),
            ("mount_id_matches", lambda fd, path: path == self.volume),
            ("inspect_volume", lambda uuid, mount: {"status": "available"}),
        ):
            p = patch.object(reader, name, value)
            p.start()
            self.addCleanup(p.stop)

    def guard(self, name, allowed=ALLOWED, approvals=frozenset({reader.ELIGIBILITY})):
        return RuntimeGuardian(self.folder / name, Policy(allowed, approvals))

    def make_claim(self, data=DATA):
        s = self.source.stat()
        e = InventoryEntry(ROOT+b"/fixture.jsonl", s.st_size, s.st_mtime_ns,
                           s.st_ino, s.st_ctime_ns)
        return SourceClaim(self.scope.uuid, ROOT, e, "jsonl",
                           sha256(data).hexdigest(), "a"*64)

    def token(self, claim=None, guardian=None, scope=None):
        return (guardian or self.guardian).approve(reader.ELIGIBILITY,
                (scope or self.scope).approval_scope(claim or self.claim))

    def run_preview(self, claim=None, token=None, guardian=None, scope=None, cancelled=NO):
        g, c, s = guardian or self.guardian, claim or self.claim, scope or self.scope
        return reader.guarded_preview(g, s, c,
            approval=self.token(c, g, s) if token is None else token, cancelled=cancelled)

    def test_exact_preview_and_one_use_audit(self):
        before = self.source.stat()
        token = self.token()
        result = self.run_preview(token=token)
        self.assertEqual(result, preview(self.claim, DATA, cancelled=NO))
        after = self.source.stat()
        self.assertEqual((before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns),
                         (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns))
        self.assertEqual(self.source.read_bytes(), DATA)
        self.assertTrue(self.guardian.audit(action=reader.ELIGIBILITY, decision="allow"))
        with self.assertRaises(PermissionError):
            self.run_preview(token=token)

    def test_permissions_and_scope_before_any_open(self):
        with patch.object(reader, "pin_volume", side_effect=AssertionError("opened source")):
            with self.assertRaises(PermissionError):
                self.run_preview(token="")
            with self.assertRaises(PermissionError):
                self.run_preview(claim=replace(self.claim, eligibility_evidence_sha256="b"*64),
                                 token=self.token())
            bad = self.guard("always.sqlite", ALLOWED | {reader.ELIGIBILITY}, frozenset())
            with self.assertRaises(PermissionError):
                self.run_preview(guardian=bad, token="not-a-grant")
            for action in (reader.READ, reader.PREVIEW):
                g = self.guard(action+".sqlite", ALLOWED-{action})
                with self.assertRaises(PermissionError):
                    self.run_preview(guardian=g)
            with self.assertRaises(PermissionError):
                self.run_preview(claim=replace(self.claim, volume_uuid="other"), token=self.token())
            other_scope = replace(self.scope, mountpoint=str(self.folder/"other"))
            with self.assertRaises(PermissionError):
                self.run_preview(scope=other_scope, token=self.token())

    def test_wrong_digest_stale_observation_and_unavailable_volume(self):
        with self.assertRaises(PermissionError):
            self.run_preview(claim=replace(self.claim, sha256="b"*64))
        self.source.write_bytes(DATA.replace(b"fixture", b"changed"))
        with self.assertRaises(PermissionError):
            self.run_preview()
        self.claim = self.make_claim(DATA.replace(b"fixture", b"changed"))
        with patch.object(reader, "pin_volume", side_effect=RuntimeError("Unavailable")):
            with self.assertRaises(RuntimeError):
                self.run_preview()

    def test_hardlinks_symlink_and_fifo_before_payload_read(self):
        with patch.object(reader, "_read", side_effect=AssertionError("read payload")):
            alias = self.source.with_name("alias.jsonl")
            os.link(self.source, alias)
            self.claim = self.make_claim()
            with self.assertRaises(PermissionError):
                self.run_preview()
            alias.unlink()
            self.source.unlink()
            alias.write_bytes(DATA)
            self.source.symlink_to(alias)
            self.claim = self.make_claim()
            with self.assertRaises(PermissionError):
                self.run_preview()
            self.source.unlink()
            os.mkfifo(self.source)
            # Keep the valid previous size claim; no FIFO read/open for IO.
            with self.assertRaises(PermissionError):
                self.run_preview()

    def test_ancestor_symlink_and_post_parse_rename(self):
        actual = self.source.parent
        hidden = actual.with_name("moved")
        actual.rename(hidden)
        actual.symlink_to(hidden, target_is_directory=True)
        with patch.object(reader, "_read", side_effect=AssertionError("read payload")):
            with self.assertRaises(OSError):
                self.run_preview()
        actual.unlink()
        hidden.rename(actual)
        real = reader.preview
        def rename_after(*args, **kwargs):
            result = real(*args, **kwargs)
            actual.rename(hidden)
            actual.mkdir()
            self.source.write_bytes(DATA)
            return result
        with patch.object(reader, "preview", side_effect=rename_after):
            with self.assertRaises(PermissionError):
                self.run_preview()

    def test_cancellation_and_guardian_revocation_after_parse(self):
        with patch.object(reader, "pin_volume", side_effect=AssertionError("opened source")):
            with self.assertRaises(InterruptedError):
                self.run_preview(cancelled=lambda: True)
        real = reader.preview
        def revoked(*args, **kwargs):
            result = real(*args, **kwargs)
            self.guardian.set_stopped(True)
            return result
        with patch.object(reader, "preview", side_effect=revoked):
            with self.assertRaises(InterruptedError):
                self.run_preview()
        self.assertTrue(self.guardian.status()["stopped"])

    def test_second_read_detects_changed_bytes_and_mount_recheck(self):
        real = reader.preview
        def tamper(*args, **kwargs):
            result = real(*args, **kwargs)
            self.source.write_bytes(DATA.replace(b"fixture", b"changed"))
            return result
        with patch.object(reader, "preview", side_effect=tamper):
            with self.assertRaises(PermissionError):
                self.run_preview()
        self.source.write_bytes(DATA)
        self.claim = self.make_claim()
        with patch.object(reader, "mount_id_matches", return_value=False):
            with self.assertRaises(PermissionError):
                self.run_preview()

    def test_distinct_ancestor_with_same_inode_fails(self):
        # Move directory tree but restore the original file under new parent.
        real = reader.preview
        old = self.source.parent
        moved = old.with_name("old")
        def swap(*args, **kwargs):
            result = real(*args, **kwargs)
            old.rename(moved)
            old.mkdir()
            (moved/self.source.name).rename(self.source)
            return result
        with patch.object(reader, "preview", side_effect=swap):
            with self.assertRaises(PermissionError):
                self.run_preview()

    def test_cancellation_during_read_and_timeout(self):
        real = os.pread
        seen = []
        def observed(*args, **kwargs):
            piece = real(*args, **kwargs)
            seen.append(len(piece))
            return piece
        with patch.object(os, "pread", side_effect=observed):
            with self.assertRaises(InterruptedError):
                self.run_preview(cancelled=lambda: bool(seen))
        self.assertEqual(seen, [len(DATA)])
        with patch.object(reader, "monotonic", side_effect=(0, 31)), \
                patch.object(reader, "pin_volume", side_effect=AssertionError("opened source")):
            with self.assertRaises(InterruptedError):
                self.run_preview()

    def test_second_pin_rejects_distinct_volume_directory(self):
        original = reader.pin_volume
        other = self.folder / "other-volume"
        other.mkdir()
        calls = []
        @contextmanager
        def changed(uuid, mountpoint):
            calls.append(1)
            if len(calls) == 1:
                with original(uuid, mountpoint) as fd:
                    yield fd
            else:
                fd = os.open(other, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    yield fd
                finally:
                    os.close(fd)
        with patch.object(reader, "pin_volume", changed):
            with self.assertRaises(PermissionError):
                self.run_preview()
        self.assertEqual(len(calls), 2)

    def test_scope_validation(self):
        for mount in ("/", "//tmp", "relative", "/tmp/../data", "/tmp//a", "/tmp/\x00a"):
            with self.subTest(mount=mount), self.assertRaises(ValueError):
                replace(self.scope, mountpoint=mount)
        for root in (b"Library", b"Library/Quarantine", b"Library/Derivatives", b"Downloads/Completed"):
            with self.subTest(root=root), self.assertRaises(ValueError):
                replace(self.scope, source_root=root)


if __name__ == "__main__":
    unittest.main()
