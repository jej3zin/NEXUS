import json
import os
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_semantic_sources as sources
import qualify_library_semantic_isolation as iso
import qualify_library_semantic_native as native
import qualify_library_semantic_crash
sys.path.remove(str(SCRIPTS))


class ClassifiedSourceFixtureTests(unittest.TestCase):
    def run_sources(self,probe):
        with TemporaryDirectory() as tmp,patch.object(iso,"wait_empty") as cleanup, \
                patch.object(iso,"snapshot"):
            result=sources.qualifies(Path(tmp),None,None,None,probe=probe)
            self.assertGreaterEqual(cleanup.call_count,4)
            return result

    def envelope(self,case):
        vector=[0.0,1.0] if case=="source-contrast" else [1.0,0.0]
        return 200,json.dumps(dict(model=native.MODEL,
            embeddings=[vector+[0.0]*766],prompt_eval_count=12)).encode()

    def test_exact_classified_sources_through_guarded_wire(self):
        seen=[]
        def probe(decoy,bundle,group,stop,prepared,*,case):
            self.assertFalse(stop())
            self.assertEqual(prepared.body,native.fixed_body(case))
            seen.append(case)
            return self.envelope(case)
        out=self.run_sources(probe)
        self.assertEqual(len(seen),7)
        self.assertEqual(seen.count("r4a"),2)
        self.assertEqual(seen.count("source-related"),2)
        self.assertEqual(seen.count("source-related2"),2)
        self.assertEqual(seen.count("source-contrast"),1)
        facts=out["rankings"]["fact_claims"]["hits"]
        fiction=out["rankings"]["fiction"]["hits"]
        self.assertEqual((len(facts),len(fiction)),(3,2))
        self.assertEqual(len({(h["job_sha256"],h["ordinal"]) for h in facts+fiction}),5)
        self.assertEqual(len({h["record_sha256"] for h in facts+fiction}),3)
        self.assertFalse(out["production_qualified"])
        self.assertFalse(out["physical_ext4"])

    def test_invalid_response_rejected_and_cleanup(self):
        sent=[]
        def probe(*args,case):
            sent.append(case)
            return 200,b'{}'
        with TemporaryDirectory() as tmp,patch.object(iso,"wait_empty") as cleanup, \
                patch.object(iso,"snapshot"),self.assertRaises(ValueError):
            sources.qualifies(Path(tmp),None,None,None,probe=probe)
        self.assertEqual(sent,["r4a"])
        self.assertEqual(cleanup.call_count,2)

    def test_interrupted_request_has_no_second_class(self):
        sent=[]
        def probe(*args,case):
            sent.append(case)
            if len(sent)==2:
                raise InterruptedError("Simulated transport cancellation")
            return self.envelope(case)
        with TemporaryDirectory() as tmp,patch.object(iso,"wait_empty") as cleanup, \
                patch.object(iso,"snapshot"),self.assertRaises(InterruptedError):
            sources.qualifies(Path(tmp),None,None,None,probe=probe)
        self.assertEqual(len(sent),2)
        self.assertEqual(cleanup.call_count,2)

    def test_fixed_jsonl_is_canonical_not_plain_text(self):
        for case in native.SOURCE_CASES:
            self.assertEqual(json.loads(native.CASES[case]),
                             {"text":native.CASES[case.removeprefix("source-")]})
            self.assertNotEqual(native.fixed_body(case),
                                native.fixed_body(case.removeprefix("source-")))

    def test_challenge_stop_reopens_fresh_then_drift_denied(self):
        seen=[]
        def probe(decoy,bundle,group,stop,prepared,*,case,on_sent=None):
            self.assertFalse(stop())
            self.assertEqual(prepared.body,native.fixed_body(case))
            seen.append((case,on_sent is not None))
            if on_sent:
                on_sent()
                self.assertTrue(stop())
                raise InterruptedError("Simulated sent request STOP")
            return self.envelope(case)
        with TemporaryDirectory() as tmp,patch.object(iso,"wait_empty"),patch.object(iso,"snapshot"):
            result=sources.qualifies(Path(tmp),None,None,None,probe=probe,challenge=True)
        evidence=result["challenge"]
        self.assertTrue(evidence["stop_no_result"])
        self.assertTrue(evidence["busy_lease_denied"])
        self.assertTrue(evidence["replay_denied"])
        self.assertTrue(evidence["drift_no_result"])
        self.assertNotEqual(evidence["fresh_attempt_sha256"],evidence["stopped_attempt_sha256"])
        self.assertEqual(len(seen),12)
        self.assertEqual(sum(held for _,held in seen),1)

    def test_challenge_rejects_response_without_stop(self):
        def probe(*args,case,on_sent=None):
            return self.envelope(case)
        with TemporaryDirectory() as tmp,patch.object(iso,"wait_empty"),patch.object(iso,"snapshot"), \
                self.assertRaises(RuntimeError):
            sources.qualifies(Path(tmp),None,None,None,probe=probe,challenge=True)

    def test_crash_controller_real_process_and_durable_approval_recovery(self):
        if not hasattr(os,"pidfd_open"):
            self.skipTest("Linux pidfd required")
        # The suite may own unrelated children. Prove that an already live
        # child is neither reaped nor signalled by the dedicated supervisor.
        with subprocess.Popen([sys.executable,"-c","import sys;sys.stdin.buffer.read()"],
                              stdin=subprocess.PIPE) as unrelated:
            try:
                result=subprocess.run(
                    [sys.executable,str(Path(__file__).resolve()),
                     "ClassifiedSourceFixtureTests._crash_controller_case"],
                    env={**os.environ,"PYTHONPATH":str(Path(__file__).resolve().parents[1])},
                    capture_output=True,text=True,timeout=90)
                self.assertIsNone(unrelated.poll())
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            finally:
                unrelated.stdin.close()
                unrelated.wait(timeout=5)
            self.assertEqual(unrelated.returncode,0)

    def _crash_controller_case(self):
        import select
        import qualify_library_semantic_crash as crash
        if not hasattr(os,"pidfd_open"):
            self.skipTest("Linux pidfd required")
        # Native wire/inference/cgroup substituted; real controller and its
        # uniquely owned child are killed/reaped through the real pidfd path.
        child_script = (
            "import ctypes,os,signal,sys;"
            "assert ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)==0;"
            "assert os.getppid()==int(sys.argv[1]);"
            "print('READY',flush=True);signal.pause()"
        )
        def probe(decoy,bundle,group,stop,prepared,*,case,on_sent_pid=None):
            self.assertFalse(stop())
            self.assertEqual(prepared.body,native.fixed_body(case))
            if on_sent_pid:
                proc=subprocess.Popen([sys.executable,"-c",child_script,str(os.getpid())],
                    stdout=subprocess.PIPE)
                try:
                    self.assertTrue(select.select([proc.stdout],[],[],5)[0])
                    self.assertEqual(proc.stdout.readline(),b"READY\n")
                    on_sent_pid(proc.pid)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
                    proc.stdout.close()
                raise AssertionError("Crash marker unexpectedly returned")
            return self.envelope(case)
        with TemporaryDirectory() as tmp,patch.object(iso,"wait_empty"),patch.object(iso,"snapshot"), \
                patch.object(crash,"check_group"):
            out=sources.qualifies(Path(tmp),None,None,None,probe=probe,crash=True)
        evidence=out["crash"]
        self.assertTrue(evidence["controller_sigkill"])
        self.assertTrue(evidence["native_pidfd_exited"])
        self.assertTrue(evidence["descendants_collected"])
        self.assertTrue(evidence["prior_instance_grants_denied"])
        self.assertTrue(evidence["child_approval_audit"])
        self.assertTrue(evidence["ledger_unchanged"])
        self.assertTrue(evidence["lease_released"])
        self.assertEqual(evidence["accepted_before_crash"],0)
        self.assertNotEqual(evidence["fresh_attempt_sha256"],evidence["crashed_attempt_sha256"])
        self.assertEqual(len(out["rankings"]["fact_claims"]["hits"]),3)

    def test_crash_marker_rejects_truncated_or_invalid_identity(self):
        import os
        import qualify_library_semantic_crash as crash
        for raw in (b"bad",crash.FRAME.pack(123,b"x"*64,b"a"*64)):
            with self.subTest(raw=raw):
                r,w=os.pipe()
                try:
                    os.write(w,raw)
                    os.close(w)
                    with self.assertRaises(RuntimeError):
                        crash.read_marker(r,1)
                finally:
                    os.close(r)

    def test_physical_args_fail_closed(self):
        uuid="808244f3-573c-4993-8c38-910e7080de2f"
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            native.validate_physical_args(path,uuid,True,False)
            native.validate_physical_args(path,uuid,False,True)
            for args in ((path,None,True,False),(None,uuid,True,False),
                         (path,uuid,False,False),(path,uuid,True,True),
                         (Path("/"),uuid,False,True),(path,"bad",True,False)):
                with self.subTest(args=args),self.assertRaises(RuntimeError):
                    native.validate_physical_args(*args)

    def test_physical_mount_rejection_never_falls_back(self):
        from types import SimpleNamespace
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            with patch.object(sources.storage,"physical_target",side_effect=RuntimeError("wrong fs")), \
                    patch.object(sources.storage,"fixture_volume",side_effect=AssertionError("fallback")), \
                    self.assertRaisesRegex(RuntimeError,"wrong fs"):
                sources.qualifies(path,None,SimpleNamespace(),None,challenge=True,physical_uuid="bad")
            self.assertEqual(list(path.iterdir()),[])

    def test_retained_physical_layout_with_explicit_mount_substitution(self):
        from contextlib import contextmanager
        from hashlib import sha256
        from types import SimpleNamespace
        import sqlite3
        from contextlib import closing
        # Simulate physical mount checks only. Real filesystem, DBs and
        # guardian handling; fake native transport. No physical acceptance.
        def probe(decoy,bundle,group,stop,prepared,*,case,on_sent=None):
            if on_sent:
                on_sent()
                raise InterruptedError("fixture stop")
            return self.envelope(case)
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"Library").mkdir(mode=0o700)
            sentinel=root/"Library"/"existing"
            sentinel.write_bytes(b"untouched")
            @contextmanager
            def pin(uuid,mountpoint):
                with sources.storage.fixture_volume(root) as (u,m,fd):
                    self.assertEqual((uuid,mountpoint),(u,m))
                    yield fd
            with patch.object(sources.storage,"physical_target",return_value=("fixture-volume",tmp)), \
                    patch.object(sources.storage,"mount_id_matches",return_value=True), \
                    patch.object(sources.storage,"pin_volume",side_effect=pin), \
                    patch.object(native,"native_probe",probe),patch.object(iso,"wait_empty"), \
                    patch.object(iso,"snapshot"):
                # Use only the fixed fixture adapter; patches are local to this test.
                result=sources.qualifies(root,None,SimpleNamespace(engine=SimpleNamespace(sha256="a"*64)),
                    None,probe=probe,challenge=True,physical_uuid="fixture-volume")
            private=root/"Library"/result["fixture_name"]
            saved=json.loads((private/"evidence.json").read_bytes())
            self.assertEqual(saved,json.loads(json.dumps(result)))
            self.assertTrue(saved["service_completion_required"])
            self.assertFalse(saved["production_qualified"])
            self.assertTrue(saved["challenge"]["drift_no_result"])
            self.assertTrue(saved["challenge"]["stop_no_result"])
            self.assertTrue(saved["fixture_name"].startswith("nexus-r6-semantic-"))
            self.assertEqual(sentinel.read_bytes(),b"untouched")
            for rel,digest in (("queue/progress.sqlite",saved["ledger_sha256"]),
                               ("security/guardian.sqlite",saved["guardian_sha256"])):
                path=private/rel
                self.assertEqual(sha256(path.read_bytes()).hexdigest(),digest)
                with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
                    self.assertEqual(db.execute("PRAGMA quick_check").fetchall(),[("ok",)])
            for item in saved["sources"]:
                path=private/"Originals"/item["filename"]
                self.assertEqual(sha256(path.read_bytes()).hexdigest(),item["source_sha256"])
                self.assertEqual(list(sources.storage.stamp(path.stat())),item["stamp"])

    def test_durable_digest_denies_symlink_and_hardlink(self):
        import os
        from hashlib import sha256
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/"file").write_bytes(b"fixture")
            (path/"sym").symlink_to(path/"file")
            fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
            try:
                self.assertEqual(sources.durable_digest(fd,"file"),sha256(b"fixture").hexdigest())
                with self.assertRaises(OSError):
                    sources.durable_digest(fd,"sym")
                os.link(path/"file",path/"hard")
                with self.assertRaises(RuntimeError):
                    sources.durable_digest(fd,"file")
            finally:
                os.close(fd)

    def test_system_args_are_distinct_and_require_exact_uuid(self):
        uuid="971b4df7-d353-4bbe-a6c5-d1b5c43e92b3"
        native.validate_system_args(uuid,None,True,False)
        native.validate_system_args(uuid,None,False,True)
        for args in ((uuid,Path("/mnt/external"),True,False),
                     (uuid,None,False,False),(uuid,None,True,True),
                     ("bad",None,False,True)):
            with self.subTest(args=args),self.assertRaises(RuntimeError):
                native.validate_system_args(*args)

    def test_system_preflight_rejects_non_ext4_or_wrong_uuid_before_creation(self):
        from types import SimpleNamespace
        uuid="971b4df7-d353-4bbe-a6c5-d1b5c43e92b3"
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            for row in ({"target":"/","uuid":uuid,"fstype":"tmpfs","options":"rw"},
                        {"target":"/","uuid":"wrong","fstype":"ext4","options":"rw"},
                        {"target":"/home","uuid":uuid,"fstype":"ext4","options":"rw"},
                        {"target":"/","uuid":uuid,"fstype":"ext4","options":"ro"}):
                with self.subTest(row=row),patch.object(sources.os,"getuid",return_value=1000), \
                     patch.object(sources.pwd,"getpwuid",return_value=SimpleNamespace(pw_dir=tmp)), \
                     patch.object(sources.subprocess,"check_output",return_value=json.dumps({"filesystems":[row]})), \
                     patch.object(sources.tempfile,"mkdtemp",side_effect=AssertionError("must not create")), \
                     self.assertRaises(RuntimeError):
                    sources.system_root(uuid)
            self.assertEqual(list(path.iterdir()),[])

    def test_system_fixture_retains_separate_unqualified_evidence(self):
        from types import SimpleNamespace
        from hashlib import sha256
        import os
        uuid="971b4df7-d353-4bbe-a6c5-d1b5c43e92b3"
        def probe(decoy,bundle,group,stop,prepared,*,case,on_sent=None):
            if on_sent:
                on_sent()
                raise InterruptedError("fixture stop")
            return self.envelope(case)
        def identity(path,expected):
            self.assertEqual(expected,uuid)
            info=path.stat()
            return info.st_dev,info.st_ino
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            existing=home/"existing"
            existing.write_bytes(b"untouched")
            with patch.object(sources.pwd,"getpwuid",return_value=SimpleNamespace(pw_dir=tmp)), \
                 patch.object(sources,"system_target",side_effect=identity), \
                 patch.object(sources.storage,"physical_target",side_effect=AssertionError("physical path")), \
                 patch.object(native,"native_probe",probe),patch.object(iso,"wait_empty"),patch.object(iso,"snapshot"):
                root=home/(sources.SYSTEM_PREFIX+"test")
                root.mkdir(mode=0o700)
                result=sources.qualifies(root,None,SimpleNamespace(engine=SimpleNamespace(sha256="a"*64)),None,
                    probe=probe,challenge=True,system_uuid=uuid)
                with self.assertRaisesRegex(RuntimeError,"fresh private home"):
                    sources.qualifies(root,None,None,None,probe=probe,challenge=True,system_uuid=uuid)
            self.assertEqual(existing.read_bytes(),b"untouched")
            private=root/"Library"/result["fixture_name"]
            content=json.loads((private/"evidence.json").read_bytes())
            self.assertEqual(content["schema"],"library-semantic-r6-system-fixture-v1")
            self.assertFalse(content["physical_ext4"])
            self.assertFalse(content["production_qualified"])
            self.assertTrue(content["volume_discovery_substituted"])
            self.assertTrue(content["system_ext4_fixture"])
            self.assertTrue(content["service_completion_required"])
            self.assertEqual(content["volume_uuid"],"fixture-volume")
            self.assertEqual(content["system_filesystem_uuid"],uuid)
            self.assertEqual(sha256((private/"queue"/"progress.sqlite").read_bytes()).hexdigest(),
                             content["ledger_sha256"])


if __name__ == "__main__":
    unittest.main()
