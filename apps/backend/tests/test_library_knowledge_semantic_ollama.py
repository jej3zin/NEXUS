import json
import os
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus import library_knowledge_semantic_ollama as w
from nexus import library_knowledge_semantic_plan as s
from nexus import library_knowledge_semantic_rank as r
from nexus import library_knowledge_semantic_worker as worker
from nexus import library_media_translation_artifacts as artifacts

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_semantic_discovery as discovery
sys.path.remove(str(SCRIPTS))


class EmbeddingWireTests(unittest.TestCase):
    def setUp(self):
        # Synthetic full digest with observed prefix, NOT the real manifest.
        self.profile=s.EmbeddingProfile("ollama","nomic-embed-text:latest","0a109f422b47"+"a"*52,2048,3)
        self.text="café — trem"
        self.req=r._request("a"*64,self.profile,sha256(self.text.encode()).hexdigest(),None)
        self.item=worker.Input(self.req,self.text)
        self.prepared=w.prepare(self.item)
        self.doc=dict(model=self.profile.model,embeddings=[[1,0,0]],prompt_eval_count=8,
                      total_duration=100,load_duration=10)

    def accept(self,doc=None,raw=None,**options):
        return w.accept(self.item,json.dumps(self.doc if doc is None else doc).encode() if raw is None else raw,
                        **(dict(expected_wire_sha256=self.prepared.wire_sha256,status=200)|options))

    def test_exact_input_no_truncate_and_cpu(self):
        body=json.loads(self.prepared.body)
        self.assertEqual(set(body),{"model","input","truncate","keep_alive","options"})
        self.assertEqual(body["input"],self.text)
        self.assertIs(body["truncate"],False)
        self.assertEqual(body["keep_alive"],"0s")
        self.assertEqual(body["options"],dict(num_ctx=2048,num_gpu=0,num_thread=2))
        self.assertNotIn("dimensions",body)
        self.assertEqual(self.prepared.wire_sha256,sha256(self.prepared.body).hexdigest())
        good=self.accept()
        self.assertEqual(good.evidence,r.capture(self.req,(1,0,0)))
        self.assertFalse(good.inference_verified)
        self.assertFalse(good.production_qualified)
        self.assertNotIn(self.text,repr(self.prepared))

    def test_reject_changed_or_unsupported_input(self):
        for item in (replace(self.item,content="changed"),
                     replace(self.item,request=replace(self.req,identity="c"*64)),
                     replace(self.item,request=replace(self.req,profile=replace(self.profile,digest="a"*64))),
                     replace(self.item,request=replace(self.req,profile=replace(self.profile,provider="llamacpp")))):
            with self.subTest(item=item),self.assertRaises(ValueError): w.prepare(item)
        text="a"*2049
        req=r._request("a"*64,self.profile,sha256(text.encode()).hexdigest(),None)
        with self.assertRaises(ValueError): w.prepare(worker.Input(req,text))
        with self.assertRaises(ValueError): w.profile_check(replace(self.profile,context_tokens=4097))
        with self.assertRaises(ValueError): w.profile_check(replace(self.profile,model="unknown:latest"))

    def test_reject_bad_envelopes_and_tokens(self):
        for changes in (dict(model="other"),dict(prompt_eval_count=True),dict(prompt_eval_count=0),
                        dict(prompt_eval_count=2049),dict(embeddings=[]),dict(embeddings=[[1,0,0],[1,0,0]]),
                        dict(embeddings=[[0,0,0]]),dict(embeddings=[[1,0]]),dict(embeddings=[[1,0,False]]),
                        dict(embeddings=[[1,0,float("nan")]]),dict(embeddings=[[1,0,float("inf")]]),
                        dict(total_duration=-1),dict(load_duration=True),dict(error="truncated")):
            with self.subTest(changes=changes),self.assertRaises(ValueError): self.accept(self.doc|changes)
        for raw in (b'{"model":"x","model":"y"}',b"{}",b"\xff",b" "*(w.MAX_ENVELOPE+1)):
            with self.assertRaises(ValueError): self.accept(raw=raw)
        for opts in (dict(status=400),dict(status=True),dict(expected_wire_sha256="f"*64)):
            with self.assertRaises(ValueError): self.accept(**opts)


class DiscoveryTests(unittest.TestCase):
    def test_selected_only_and_reject_ambiguous_or_changed(self):
        name="nomic-embed-text:latest"
        item=dict(name=name,digest=w.CANDIDATES[name]+"a"*52,size=100)
        self.assertEqual(discovery.selected_models({"models":[{"name":"private-model"},item]}),
            [dict(model=name,manifest_digest_claim=item["digest"],size_bytes_claim=100)])
        for rows in ([item,item], [item|{"digest":"f"*64}], [item|{"size":True}],
                     [item|{"size":w.MAX_BUNDLE_BYTES+1}]):
            with self.assertRaises(ValueError): discovery.selected_models({"models":rows})
        self.assertEqual(discovery.selected_models({"models":[]}),[])

    def test_exact_v2_metadata_without_opening_weight_blobs(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            entries=[dict(mediaType=kind,digest="sha256:"+sha256(data).hexdigest(),size=len(data))
                     for kind,data in ((artifacts.CONFIG,b"{}"),(artifacts.MODEL,b"GGUFfixture"))]
            raw=json.dumps(dict(schemaVersion=2,mediaType="application/vnd.docker.distribution.manifest.v2+json",
                                config=entries[0],layers=entries[1:])).encode()
            digest=sha256(raw).hexdigest()
            (root/"blobs").mkdir()
            manifest=root/artifacts.manifest_relative(digest)
            manifest.write_bytes(raw)
            tag=root/"manifests-v2/ollama.com/library/nomic-embed-text/latest"
            tag.parent.mkdir(parents=True)
            tag.symlink_to(artifacts.tag_target(digest))
            record=dict(model="nomic-embed-text:latest",manifest_digest_claim=digest)
            with patch.dict(w.CANDIDATES,{record["model"]:digest[:12]}):
                good=discovery.inspect_manifest(root,record)
                self.assertEqual(good["manifest_sha256"],digest)
                self.assertTrue(good["manifest_verified"])
                self.assertFalse(good["blobs_verified"])
                self.assertEqual(len(good["layers"]),2)
                # No blob files beyond the manifest exist; no weight reads.
                self.assertEqual(list((root/"blobs").iterdir()),[manifest])
                tag.unlink()
                tag.symlink_to(manifest)
                with self.assertRaises(ValueError): discovery.inspect_manifest(root,record)
                tag.unlink()
                tag.symlink_to(artifacts.tag_target(digest))
                manifest.write_bytes(raw+b" ")
                with self.assertRaises(ValueError): discovery.inspect_manifest(root,record)
                manifest.unlink()
                manifest.symlink_to("/dev/null")
                with self.assertRaises(OSError): discovery.inspect_manifest(root,record)
                manifest.unlink()
                os.mkfifo(manifest)
                with self.assertRaises(ValueError): discovery.inspect_manifest(root,record)
