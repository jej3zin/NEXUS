import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

from nexus import library_knowledge_semantic_artifacts as gate
from nexus import library_knowledge_semantic_ollama as wire
from nexus.library_media_translation_artifacts import Artifact
from nexus.guardian import Policy,RuntimeGuardian

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_semantic_native as native
import qualify_library_semantic_isolation as iso
sys.path.remove(str(SCRIPTS))


class NativeContractTests(unittest.TestCase):
    def bundle(self):
        items=tuple(Artifact(str(path),i+10,(1,i,size,1,1),digest)
                    for i,(path,digest,size) in enumerate(iso.bundle_paths(gate)))
        return gate.Bundle(items[0],items[1:])

    def guardian(self,root,allowed=None):
        return RuntimeGuardian(root/"guardian.sqlite",Policy(allowed=frozenset(
            native.ACTIONS if allowed is None else allowed)))

    def envelope(self,**changes):
        obj=dict(model=native.MODEL,embeddings=[[1.0]+[0.0]*(native.DIMENSIONS-1)],
                 prompt_eval_count=12,total_duration=100,load_duration=10)
        return json.dumps(obj|changes).encode()

    def test_exact_fixed_wire_and_private_command(self):
        item=native.fixture_item()
        prepared=wire.prepare(item)
        self.assertEqual(prepared.body,native.fixed_body())
        self.assertEqual(item.request.profile.digest,gate.DIGEST)
        self.assertEqual(item.request.profile.dimensions,768)
        self.assertEqual(prepared.wire_sha256,sha256(native.fixed_body()).hexdigest())
        cmd=native.sandbox_command("/tmp/nexus-semantic-host-foo/decoy",self.bundle(),prepared.wire_sha256)
        self.assertIn("--unshare-all",cmd)
        self.assertIn("--remount-ro",cmd)
        self.assertIn("/qualify/worker.py",cmd)
        self.assertEqual(cmd[cmd.index("--")+1:],["/usr/bin/python3","-I","-S",
            "/qualify/native.py","--inside","--wire-sha256",prepared.wire_sha256])
        self.assertNotIn("/var/lib/ollama",cmd)
        with self.assertRaises(RuntimeError):
            native.sandbox_command("/tmp/decoy",self.bundle(),"f"*64)

    def test_inventory_exact_version_and_manifest(self):
        version=dict(version=native.VERSION)
        row=dict(name=native.MODEL,digest=gate.DIGEST)
        native.validate_inventory(version,dict(models=[row]),gate.DIGEST)
        for bad in ([],[row,row],[row|{"digest":"f"*64}],[row|{"name":"other"}]):
            with self.assertRaises(RuntimeError):
                native.validate_inventory(version,dict(models=bad),gate.DIGEST)
        with self.assertRaises(RuntimeError):
            native.validate_inventory(dict(version="other"),dict(models=[row]),gate.DIGEST)

    def test_transport_rejects_arbitrary_endpoint_or_payload(self):
        with patch.object(native.http.client,"HTTPConnection",side_effect=AssertionError("Unexpected network")):
            for path,body in (("/api/generate",native.fixed_body()),("/api/embed",b"{}"),
                              ("/api/pull",None),("/api/tags",b"{}")):
                with self.assertRaises(RuntimeError):
                    native.local_http(path,body=body)

    def test_guardian_wire_and_evidence_after_cleanup(self):
        with TemporaryDirectory() as tmp:
            guardian=self.guardian(Path(tmp))
            with patch.object(native,"native_probe",return_value=(200,self.envelope())) as call:
                evidence=native.qualification(guardian,None,self.bundle(),None)
            call.assert_called_once()
            self.assertEqual(evidence["dimensions"],768)
            self.assertEqual(evidence["manifest_sha256"],gate.DIGEST)
            self.assertFalse(evidence["production_qualified"])
            self.assertNotIn("values",evidence)
            self.assertNotIn("embeddings",evidence)
            self.assertTrue(all(guardian.audit(action=a,decision="allow") for a in native.ACTIONS))

    def test_denied_permission_invalid_envelope_and_revocation(self):
        for denied in native.ACTIONS:
            with self.subTest(action=denied),TemporaryDirectory() as tmp:
                guardian=self.guardian(Path(tmp),set(native.ACTIONS)-{denied})
                with patch.object(native,"native_probe",side_effect=AssertionError("Unexpected launch")):
                    with self.assertRaises(PermissionError):
                        native.qualification(guardian,None,self.bundle(),None)
        with TemporaryDirectory() as tmp:
            guardian=self.guardian(Path(tmp),(*native.ACTIONS,"guardian.stop"))
            for raw in (self.envelope(embeddings=[[1.0,0.0]]),
                        self.envelope(prompt_eval_count=0),self.envelope(model="other")):
                with patch.object(native,"native_probe",return_value=(200,raw)),self.assertRaises(ValueError):
                    native.qualification(guardian,None,self.bundle(),None)
            def revoked(*args):
                guardian.set_stopped(True)
                return 200,self.envelope()
            with patch.object(native,"native_probe",side_effect=revoked),self.assertRaises(InterruptedError):
                native.qualification(guardian,None,self.bundle(),None)

    def test_revoked_before_native_spawn(self):
        with patch.object(native.subprocess,"Popen",side_effect=AssertionError("Unexpected launch")):
            with self.assertRaises(InterruptedError):
                native.native_probe(None,None,None,lambda:True,None)

    def test_inside_fixed_endpoint_order_and_cleanup(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import Mock
        import base64
        events=[]
        proc=Mock()
        proc.poll.return_value=None
        proc.pid=12345
        def reply(path,**kw):
            events.append(path)
            if path=="/api/version":
                return 200,json.dumps(dict(version=native.VERSION)).encode()
            if path=="/api/tags":
                return 200,json.dumps(dict(models=[dict(name=native.MODEL,digest=gate.DIGEST)])).encode()
            self.assertEqual(kw["body"],native.fixed_body())
            kw["sent"]()
            return 200,self.envelope()
        before=list(sys.path)
        stdout,stderr=StringIO(),StringIO()
        try:
            with patch.dict(sys.modules,{"worker":iso}), \
                 patch.object(iso,"inside",side_effect=lambda hold:events.append("isolation")), \
                 patch.object(native.Path,"mkdir"), \
                 patch.object(native.subprocess,"Popen",return_value=proc) as spawn, \
                 patch.object(native.os,"killpg") as kill, \
                 patch.object(native,"local_http",side_effect=reply), \
                 redirect_stdout(stdout),redirect_stderr(stderr):
                native.inside(sha256(native.fixed_body()).hexdigest())
            self.assertEqual(events,["isolation","/api/version","/api/tags","/api/embed"])
            self.assertEqual(spawn.call_args.args[0],(str(gate.ENGINE),"serve"))
            self.assertEqual(spawn.call_args.kwargs["env"]["OLLAMA_NO_CLOUD"],"1")
            self.assertEqual(spawn.call_args.kwargs["env"]["OLLAMA_HOST"],"127.0.0.1:11434")
            kill.assert_called_once()
            proc.wait.assert_called_once_with(timeout=5)
            marker,frame=stdout.getvalue().splitlines()
            self.assertEqual(marker,"REQUEST_SENT")
            word,digest,status,data=frame.split(" ")
            self.assertEqual((word,digest,status),("RESULT",sha256(native.fixed_body()).hexdigest(),"200"))
            self.assertEqual(base64.b64decode(data),self.envelope())
        finally:
            sys.path[:]=before
