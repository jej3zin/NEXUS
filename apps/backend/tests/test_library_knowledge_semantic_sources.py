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
