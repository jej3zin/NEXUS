from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import os
import signal
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_storage as storage
from nexus import library_media_store as m
from nexus import library_media_subtitles as s
from nexus.library_inventory import InventoryEntry
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

SOURCE = b"1\n00:00:01,000 --> 00:00:03,000\nA new day.\n"
PROPOSALS = (s.Translation(1, "Um novo dia."),)
NO = lambda: False
ALLOWED = frozenset({m.READ, m.PUBLISH, m.INSPECT, m.RECOVER, "guardian.stop", "guardian.resume"})


class MediaStoreTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.volume = self.root / "volume"
        self.source = self.volume / "Library/Movies/example.srt"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(SOURCE)
        self.store = self.volume / "Library/Derivatives/Media"
        self.store.mkdir(parents=True, mode=0o700)
        self.scope = m.Scope("test-volume", str(self.volume), "Library/Movies",
                             "Library/Derivatives/Media", 0)
        self.guardian = self.guard("guardian.sqlite")
        self.intent = self.make_intent()

        # Substitute physical-volume discovery only (root filesystem prohibited
        # by actual pin_volume). All child IO, mount IDs, fsync and rename real.
        @contextmanager
        def pin(uuid, mountpoint):
            self.assertEqual((uuid, mountpoint), ("test-volume", str(self.volume)))
            fd = os.open(self.volume, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                yield fd
            finally:
                os.close(fd)
        for module, name, value in (
            (m, "pin_volume", pin),
            (storage, "mount_id_matches", lambda fd, path: path == self.volume),
            (storage, "inspect_volume", lambda uuid, mount: {"status": "available"}),
        ):
            p = patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)

    def guard(self, name, allowed=ALLOWED, approved=frozenset({m.ELIGIBILITY})):
        return RuntimeGuardian(self.root / name, Policy(allowed, approved))

    def make_intent(self, proposals=PROPOSALS):
        info = self.source.stat()
        entry = InventoryEntry(b"Library/Movies/example.srt", info.st_size,
                               info.st_mtime_ns, info.st_ino, info.st_ctime_ns)
        result = s.derive_ptbr(SOURCE, proposals, source_language_claim="en")
        return m.Intent(entry, result.source_sha256, result.output_sha256,
                        sha256(b"synthetic source reviewed").hexdigest(), "en")

    def token(self, intent=None, guardian=None):
        return (guardian or self.guardian).approve(m.ELIGIBILITY,
                    (intent or self.intent).approval_scope(self.scope))

    def publish(self, intent=None, proposals=PROPOSALS, guardian=None, token=None, cancelled=NO):
        g = guardian or self.guardian
        i = intent or self.intent
        return m.guarded_publish(g,self.scope,i,proposals,
                    approval=token if token is not None else self.token(i,g),cancelled=cancelled)

    def inspect(self, result, intent=None):
        return m.guarded_inspect(self.guardian,self.scope,intent or self.intent,
                                 result.version_id,cancelled=NO)

    def test_publish_inspect_and_separate_versions(self):
        before = self.source.stat()
        result = self.publish()
        self.assertTrue(result.review_required)
        self.assertFalse(result.production_qualified)
        self.assertEqual(result,self.inspect(result))
        data = (self.store/result.version_id/"subtitle.srt").read_bytes()
        self.assertEqual(s.parse_srt(data)[0].text,"Um novo dia.")
        self.assertEqual(sha256(data).hexdigest(),result.output_sha256)
        self.assertEqual(sha256((self.store/result.version_id/"manifest.json").read_bytes()).hexdigest(),
                         result.version_id)
        proposals = (s.Translation(1,"Outro dia."),)
        intent = self.make_intent(proposals)
        other = self.publish(intent,proposals)
        self.assertNotEqual(result.version_id,other.version_id)
        self.assertEqual(self.inspect(result),result)
        self.assertEqual(self.inspect(other,intent),other)
        self.assertEqual(self.source.read_bytes(),SOURCE)
        self.assertEqual(m._stamp(self.source.stat()),m._stamp(before))
        self.assertEqual(len(list(self.store.iterdir())),2)

    def test_duplicates_and_token_reuse(self):
        token=self.token()
        result=self.publish(token=token)
        with self.assertRaises(PermissionError):
            self.publish(token=token)
        with self.assertRaises(FileExistsError):
            self.publish()
        self.assertEqual(list(self.store.iterdir()),[self.store/result.version_id])
        self.assertEqual(self.inspect(result),result)

    def test_independent_approval_and_exact_output(self):
        wrong = replace(self.intent,eligibility_evidence_sha256="a"*64)
        with self.assertRaises(PermissionError):
            self.publish(wrong,token=self.token())
        g=self.guard("allowed.sqlite",ALLOWED|{m.ELIGIBILITY},frozenset())
        with self.assertRaises(PermissionError):
            self.publish(guardian=g,token="not-a-grant")
        g=self.guard("denied.sqlite",ALLOWED-{m.PUBLISH})
        with self.assertRaises(PermissionError):
            self.publish(guardian=g)
        with self.assertRaises(PermissionError):
            self.publish(proposals=(s.Translation(1,"Outro dia."),))
        self.assertEqual(list(self.store.iterdir()),[])

    def test_bad_volume_paths_and_permission(self):
        for root in ("Library/Quarantine", "Library/Movies/../Other", "Library/Derivatives"):
            with self.subTest(root=root), self.assertRaises(ValueError):
                replace(self.scope,source_root=root)
        with self.assertRaises(ValueError):
            replace(self.scope,store_root="Library/Movies")
        wrong=replace(self.intent,entry=replace(self.intent.entry,path=b"Library/Movies/../example.srt"))
        with self.assertRaises(ValueError):
            wrong.approval_scope(self.scope)
        self.store.chmod(0o755)
        with self.assertRaises(PermissionError):
            self.publish()
        self.store.chmod(0o700)
        with patch.object(m,"pin_volume",side_effect=RuntimeError("Unavailable")):
            with self.assertRaises(RuntimeError):
                self.publish()

    def test_changed_source_symlink_hardlink_and_fifo(self):
        self.source.write_bytes(SOURCE.replace(b"new",b"old"))
        with self.assertRaises(PermissionError):
            self.publish()
        self.source.write_bytes(SOURCE)
        self.intent=self.make_intent()
        alias=self.source.with_name("alias.srt")
        os.link(self.source,alias)
        with self.assertRaises(PermissionError):
            self.publish()
        alias.unlink()
        self.intent=self.make_intent()
        self.source.unlink()
        alias.write_bytes(SOURCE)
        self.source.symlink_to(alias)
        with self.assertRaises(PermissionError):
            self.publish()
        self.source.unlink()
        os.mkfifo(self.source)
        with self.assertRaises(PermissionError):
            self.publish()
        self.assertEqual(list(self.store.iterdir()),[])

    def test_cancel_after_stage_is_passive_recoverable(self):
        original=m._write
        stop=False
        def interrupted(*args,**kwargs):
            nonlocal stop
            original(*args,**kwargs)
            stop=True
        with patch.object(m,"_write",side_effect=interrupted):
            with self.assertRaises(InterruptedError):
                self.publish(cancelled=lambda:stop)
        pending=m.guarded_recover_pending(self.guardian,self.scope,cancelled=NO)
        self.assertTrue(pending.complete)
        self.assertEqual(len(pending.names),1)
        self.assertTrue((self.store/pending.names[0]).is_dir())
        result=self.publish()
        self.assertEqual(result,self.inspect(result))
        self.assertEqual(len(list(self.store.iterdir())),2)

    def test_stop_before_publication_and_lock_contention(self):
        fd=os.open(self.store,os.O_RDONLY|os.O_DIRECTORY)
        try:
            with worker_lease(fd):
                with self.assertRaises(WorkerBusy):
                    self.publish()
                with self.assertRaises(WorkerBusy):
                    m.guarded_recover_pending(self.guardian,self.scope,cancelled=NO)
        finally:
            os.close(fd)
        original=m._bundle
        def stop(*args,**kwargs):
            result=original(*args,**kwargs)
            self.guardian.set_stopped(True)
            return result
        with patch.object(m,"_bundle",side_effect=stop):
            with self.assertRaises((InterruptedError,PermissionError)):
                self.publish()
        self.assertEqual(len(list(self.store.iterdir())),1)
        self.assertTrue(next(self.store.iterdir()).name.startswith(".pending-"))
        self.guardian.set_stopped(False)
        self.assertEqual(len(m.guarded_recover_pending(self.guardian,self.scope,cancelled=NO).names),1)

    def test_tamper_and_atomic_no_clobber(self):
        result=self.publish()
        bundle=self.store/result.version_id
        output=bundle/"subtitle.srt"
        output.write_bytes(b"tampered")
        with self.assertRaises((PermissionError,ValueError)):
            self.inspect(result)
        fd=os.open(self.store,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.mkdir(".pending-"+"a"*32,dir_fd=fd)
            os.mkdir("b"*64,dir_fd=fd)
            with self.assertRaises(FileExistsError):
                m._publish_noreplace(fd,".pending-"+"a"*32,"b"*64)
        finally:
            os.close(fd)

    def test_source_replaced_after_staged_verification(self):
        original=m._bundle
        def change(*args,**kwargs):
            result=original(*args,**kwargs)
            other=self.source.with_name("replacement.srt")
            other.write_bytes(SOURCE)
            os.replace(other,self.source)
            return result
        with patch.object(m,"_bundle",side_effect=change):
            with self.assertRaises(PermissionError):
                self.publish()
        self.assertTrue(all(p.name.startswith(".pending-") for p in self.store.iterdir()))

    def test_abrupt_child_exit_preserves_staging_and_releases_lease(self):
        original=m._write
        pid=os.fork()
        if pid==0:
            try:
                def die(*args,**kwargs):
                    original(*args,**kwargs)
                    os.kill(os.getpid(),signal.SIGKILL)
                with patch.object(m,"_write",side_effect=die):
                    self.publish()
            except BaseException:
                os._exit(91)
            os._exit(92)
        deadline=time.monotonic()+10
        while True:
            waited,status=os.waitpid(pid,os.WNOHANG)
            if waited:
                break
            if time.monotonic()>=deadline:
                os.kill(pid,signal.SIGKILL)
                os.waitpid(pid,0)
                self.fail("Child qualification exceeded deadline")
            time.sleep(.01)
        self.assertTrue(os.WIFSIGNALED(status))
        self.assertEqual(os.WTERMSIG(status),signal.SIGKILL)
        pending=m.guarded_recover_pending(self.guardian,self.scope,cancelled=NO)
        self.assertEqual(len(pending.names),1)
        self.assertEqual(list(self.store.iterdir()),[self.store/pending.names[0]])
        result=self.publish()
        self.assertEqual(self.inspect(result),result)
        self.assertEqual(self.source.read_bytes(),SOURCE)

    def test_recovery_limit_and_denial(self):
        for name in (".pending-"+"a"*32,".pending-"+"b"*32,"unrelated"):
            (self.store/name).mkdir()
        with patch.object(m,"_MAX_INVENTORY",1):
            self.assertFalse(m.guarded_recover_pending(self.guardian,self.scope,cancelled=NO).complete)
        g=self.guard("no-recovery.sqlite",ALLOWED-{m.RECOVER})
        with self.assertRaises(PermissionError):
            m.guarded_recover_pending(g,self.scope,cancelled=NO)


if __name__ == "__main__":
    unittest.main()
