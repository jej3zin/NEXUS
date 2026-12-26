from contextlib import contextmanager
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from nexus import library_media_translation_artifacts as a


def make_manifest():
    blobs = [(a.CONFIG, b"{}"), (a.MODEL, b"GGUFsynthetic"), 
             ("application/vnd.ollama.image.template", b"template")]
    entries = [{"mediaType": kind, "digest": "sha256:"+sha256(data).hexdigest(),
                "size": len(data)} for kind, data in blobs]
    manifest = {"schemaVersion": 2, "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                "config": entries[0], "layers": entries[1:],
                "runner": "ggml", "format": "gguf"}
    return manifest, blobs


def encode(manifest):
    raw = json.dumps(manifest).encode()
    return raw, sha256(raw).hexdigest()


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        manifest, blobs = make_manifest()
        raw, digest = encode(manifest)
        (root/"blobs").mkdir()
        (root/a.manifest_relative(digest)).write_bytes(raw)
        tag = root/a.TAG
        tag.parent.mkdir(parents=True)
        tag.symlink_to(a.tag_target(digest))
        # Preserve (and deliberately ignore) a conflicting legacy manifest.
        legacy = root/a.LEGACY_MANIFEST
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(b"legacy compatibility shadow")
        for _, data in blobs:
            (root/"blobs"/("sha256-"+sha256(data).hexdigest())).write_bytes(data)
        yield root, digest, blobs


class ArtifactTests(unittest.TestCase):
    def test_exact_bundle_and_descriptor_cleanup(self):
        with fixture() as (root, digest, blobs):
            with a.pinned_bundle(root, expected_digest=digest) as artifacts:
                self.assertEqual(len(artifacts), 4)
                self.assertEqual(artifacts[0].relative, a.manifest_relative(digest))
                self.assertEqual(artifacts[0].sha256, digest)
                for item in artifacts:
                    item.verify(rehash=True)
            for item in artifacts:
                with self.assertRaises(OSError):
                    os.fstat(item.fd)

    def test_manifest_rejects_unexpected_layers_and_identity(self):
        for alter in (
            lambda obj: obj.update(schemaVersion=True),
            lambda obj: obj.update(extra="unexpected"),
            lambda obj: obj.update(runner="mlx"),
            lambda obj: obj.update(format="safetensors"),
            lambda obj: obj.update(manifests=[]),
            lambda obj: obj["layers"][0].update(digest="sha256:../bad"),
            lambda obj: obj["layers"][0].update(size=True),
            lambda obj: obj["layers"][0].update(mediaType="application/vnd.ollama.image.adapter"),
            lambda obj: obj["layers"].append(obj["layers"][0]),
            lambda obj: obj["layers"][1].update(size=a.MAX_METADATA+1),
        ):
            manifest, _ = make_manifest()
            alter(manifest)
            raw, digest = encode(manifest)
            with self.assertRaises(ValueError):
                a.descriptors(raw, expected_digest=digest)
        manifest, _ = make_manifest()
        raw, digest = encode(manifest)
        with self.assertRaises(ValueError):
            a.descriptors(raw, expected_digest="a"*64)

    def test_v2_tag_has_no_fallback_or_untrusted_symlink_resolution(self):
        for kind in ("missing", "wrong", "absolute", "regular", "changed"):
            with self.subTest(kind=kind), fixture() as (root, digest, _):
                tag = root/a.TAG
                if kind == "changed":
                    with self.assertRaises(ValueError):
                        with a.pinned_bundle(root, expected_digest=digest):
                            tag.unlink()
                            tag.symlink_to(a.tag_target("f"*64))
                    continue
                tag.unlink()
                # Even an exact legacy manifest is not a fallback.
                (root/a.LEGACY_MANIFEST).write_bytes((root/a.manifest_relative(digest)).read_bytes())
                if kind == "wrong":
                    tag.symlink_to(a.tag_target("f"*64))
                elif kind == "absolute":
                    tag.symlink_to(root/a.manifest_relative(digest))
                elif kind == "regular":
                    tag.write_bytes((root/a.manifest_relative(digest)).read_bytes())
                with self.assertRaises((OSError, ValueError)):
                    with a.pinned_bundle(root, expected_digest=digest):
                        self.fail("Unexpected V2 tag acceptance")

    def test_refuse_changed_or_nonregular_blobs(self):
        for kind in ("symlink", "fifo", "bad_hash", "changed"):
            with self.subTest(kind=kind), fixture() as (root, digest, blobs):
                path = root/"blobs"/("sha256-"+sha256(blobs[1][1]).hexdigest())
                if kind == "changed":
                    with self.assertRaises(ValueError):
                        with a.pinned_bundle(root, expected_digest=digest):
                            path.write_bytes(blobs[1][1][::-1])
                    continue
                data = path.read_bytes()
                path.unlink()
                if kind == "symlink":
                    target = root/"other"
                    target.write_bytes(data)
                    path.symlink_to(target)
                elif kind == "fifo":
                    os.mkfifo(path)
                else:
                    path.write_bytes(data[::-1])
                with self.assertRaises((ValueError, OSError)):
                    with a.pinned_bundle(root, expected_digest=digest):
                        self.fail("Unexpected bundle")

    def test_sandbox_mounts_only_exact_artifacts(self):
        path = Path(__file__).resolve().parents[3]/"scripts/qualify_library_media_translation_native.py"
        spec = importlib.util.spec_from_file_location("translation_native_fixture_test", path)
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        with fixture() as (root, digest, _):
            with a.pinned_bundle(root, expected_digest=digest) as artifacts:
                with patch.object(script.os, "readlink", return_value="net:[123]"):
                    argv = script.sandbox_command("/tmp/nexus-translation-host-test/private.txt",
                                                  99, "a"*64, artifacts)
                self.assertEqual(argv.count("--ro-bind-fd"), len(artifacts)+1)
                self.assertIn("--unshare-all", argv)
                self.assertIn("--disable-userns", argv)
                for obj in artifacts:
                    idx = argv.index("/models/"+obj.relative)
                    self.assertEqual(argv[idx-2:idx], ["--ro-bind-fd", str(obj.fd)])
                idx = argv.index("/models/"+a.TAG)
                self.assertEqual(argv[idx-2:idx], ["--symlink", a.tag_target(digest)])
                self.assertNotIn("/models/"+a.LEGACY_MANIFEST, argv)
                self.assertNotIn(str(root), argv)
                self.assertNotIn("/home", argv)
                self.assertNotIn("--share-net", argv)
        with patch.object(script.http.client, "HTTPConnection", side_effect=AssertionError("network")):
            with self.assertRaises(RuntimeError):
                script.local_http("/api/pull", body=b"{}")
            with self.assertRaises(RuntimeError):
                script.local_http("/api/generate")
        self.assertIn("MemoryMax=5368709120", script.PROPERTIES)
        self.assertIn("MemorySwapMax=0", script.PROPERTIES)

    def test_mocked_native_fixture_review_and_cleanup(self):
        path = Path(__file__).resolve().parents[3]/"scripts/qualify_library_media_translation_native.py"
        spec = importlib.util.spec_from_file_location("translation_native_fixture_mock", path)
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        from nexus import library_media_translation_ollama as ollama
        model = {"models": [{"name": ollama.MODEL, "digest": a.DIGEST}]}
        result = {"model": ollama.MODEL, "done": True, "done_reason": "stop",
                  "prompt_eval_count": 123, "eval_count": 48,
                  "response": json.dumps({"translations": [
                      {"index": 1, "text": "Leia o livro, Alice."},
                      {"index": 2, "text": "O trem parte às sete."}]})}
        for good in (True, False):
            proc = MagicMock()
            proc.poll.return_value = None
            proc.pid = 1234
            steps = [(200, json.dumps({"version": script.VERSION}).encode()),
                     (200, json.dumps(model).encode()),
                     (200 if good else 500, json.dumps(result).encode())]
            with patch.object(script.Path, "mkdir"), patch.object(script.subprocess, "Popen", return_value=proc), \
                 patch.object(script, "local_http", side_effect=steps), patch.object(script.os, "killpg"), \
                 patch("builtins.print"):
                if good:
                    script.run_fixture("a"*64)
                else:
                    with self.assertRaises(ValueError):
                        script.run_fixture("a"*64)
                proc.wait.assert_called_once_with(timeout=5)


if __name__ == "__main__":
    unittest.main()
