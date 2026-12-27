import json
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
        import os
        import select
        import subprocess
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
