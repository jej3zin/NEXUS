"""Independent retained evidence checks using generated local fixtures."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import audit_library_semantic_evidence as auditor
import qualify_library_semantic_sources as sources
import qualify_library_semantic_native as native
import qualify_library_semantic_isolation as iso
import qualify_library_semantic_crash as crash
sys.path.remove(str(SCRIPTS))


class IndependentAuditTests(unittest.TestCase):
    UUID="12345678-1234-1234-1234-123456789abc"

    def run_fixture(self,tmp,mode):
        home=Path(tmp)
        root=home/"nexus-r6-ssd-testroot"
        root.mkdir(mode=0o700)
        def identity(path,expected):
            self.assertEqual(expected,self.UUID)
            info=path.stat()
            return info.st_dev,info.st_ino
        def probe(decoy,bundle,group,stop,prepared,*,case,on_sent=None,on_sent_pid=None):
            if on_sent:
                on_sent()
                raise InterruptedError("fixture STOP")
            if on_sent_pid:
                script=("import ctypes,os,signal,sys;"
                        "assert ctypes.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)==0;"
                        "assert os.getppid()==int(sys.argv[1]);"
                        "print('READY',flush=True);signal.pause()")
                proc=subprocess.Popen([sys.executable,"-c",script,str(os.getpid())],stdout=subprocess.PIPE)
                try:
                    self.assertTrue(select.select([proc.stdout],[],[],5)[0])
                    self.assertEqual(proc.stdout.readline(),b"READY\n")
                    on_sent_pid(proc.pid)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=5)
                    proc.stdout.close()
                raise AssertionError("Crash callback returned")
            vector=[0.,1.] if case=="source-contrast" else [1.,0.]
            return 200,json.dumps(dict(model=native.MODEL,embeddings=[vector+[0.]*766],
                                       prompt_eval_count=12)).encode()
        old=os.umask(0o077)
        try:
            with patch.object(sources.pwd,"getpwuid",return_value=SimpleNamespace(pw_dir=tmp)), \
                 patch.object(sources,"system_target",side_effect=identity),patch.object(native,"native_probe",probe), \
                 patch.object(iso,"wait_empty"),patch.object(iso,"snapshot"),patch.object(crash,"check_group"), \
                 redirect_stdout(StringIO()):
                result=sources.qualifies(root,None,SimpleNamespace(engine=SimpleNamespace(sha256=auditor.ENGINE)),None,
                    probe=probe,challenge=mode=="challenge",crash=mode=="crash",system_uuid=self.UUID)
        finally:
            os.umask(old)
        return root,result["fixture_name"]

    def audit(self,root,name,mode,expected):
        fd=os.open(root,auditor.DIR)
        try:
            with redirect_stdout(StringIO()):
                return auditor.audit(fd,str(root),name,mode,self.UUID,expected,recheck=lambda:None)
        finally:
            os.close(fd)

    def test_independent_readonly_audit_and_tamper_rejection(self):
        with TemporaryDirectory() as tmp:
            root,name=self.run_fixture(tmp,"challenge")
            leaf=root/"Library"/name
            path=leaf/"evidence.json"
            raw=path.read_bytes()
            expected=sha256(raw).hexdigest()
            snapshots={p:(p.read_bytes(),auditor.stamp(p.stat())) for p in leaf.rglob("*") if p.is_file()}
            self.assertEqual(self.audit(root,name,"challenge",expected),expected)
            self.assertEqual({p:(p.read_bytes(),auditor.stamp(p.stat())) for p in snapshots},snapshots)
            with self.assertRaisesRegex(RuntimeError,"completed service log"):
                self.audit(root,name,"challenge","0"*64)
            altered=json.loads(raw)
            altered["rankings"]["fact_claims"]["hits"][0]["ordinal"]=99
            changed=json.dumps(altered,sort_keys=True,separators=(",",":")).encode()
            path.chmod(0o600)
            path.write_bytes(changed)
            with self.assertRaisesRegex(RuntimeError,"hit identity mismatch"):
                self.audit(root,name,"challenge",sha256(changed).hexdigest())

    def test_independent_crash_audit(self):
        if not hasattr(os,"pidfd_open"):
            self.skipTest("Linux pidfd required")
        # A fresh interpreter owns only this fixture's descendants; the
        # enclosing test runner is not a dedicated crash supervisor.
        result=subprocess.run(
            [sys.executable,str(Path(__file__).resolve()),
             "IndependentAuditTests._independent_crash_case"],
            env={**os.environ,"PYTHONPATH":str(Path(__file__).resolve().parents[1])},
            capture_output=True,text=True,timeout=90)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def _independent_crash_case(self):
        with TemporaryDirectory() as tmp:
            root,name=self.run_fixture(tmp,"crash")
            path=root/"Library"/name/"evidence.json"
            expected=sha256(path.read_bytes()).hexdigest()
            self.assertEqual(self.audit(root,name,"crash",expected),expected)
            with self.assertRaisesRegex(RuntimeError,"identity mismatch"):
                self.audit(root,name,"challenge",expected)


if __name__ == "__main__":
    unittest.main()
