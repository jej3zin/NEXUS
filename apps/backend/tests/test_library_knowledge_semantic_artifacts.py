import json
import os
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus import library_knowledge_semantic_artifacts as gate
from nexus import library_media_translation_artifacts as art


class ExactArtifactsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.models = self.root/"models"
        (self.models/"blobs").mkdir(parents=True)
        self.layers = []
        for kind, data in ((art.CONFIG, b"{}"), (art.MODEL, b"GGUFsynthetic"),
                           ("application/vnd.ollama.image.params", b'{"x":1}')):
            digest = sha256(data).hexdigest()
            self.layers.append((kind, digest, len(data)))
            (self.models/art.manifest_relative(digest)).write_bytes(data)
        self.weight = self.models/art.manifest_relative(self.layers[1][1])
        entries = [dict(mediaType=k, digest="sha256:"+h, size=s) for k,h,s in self.layers]
        manifest = json.dumps(dict(schemaVersion=2, mediaType="application/vnd.docker.distribution.manifest.v2+json",
                                   config=entries[0], layers=entries[1:])).encode()
        self.digest = sha256(manifest).hexdigest()
        self.manifest = self.models/art.manifest_relative(self.digest)
        self.manifest.write_bytes(manifest)
        self.tag = self.models/gate.TAG
        self.tag.parent.mkdir(parents=True)
        self.tag.symlink_to(art.tag_target(self.digest))
        self.engine = self.root/"engine"
        self.engine.write_bytes(b"\x7fELFsynthetic")
        self.engine.chmod(0o500)
        pins = patch.multiple(gate, DIGEST=self.digest, MANIFEST_BYTES=len(manifest),
                              LAYERS=tuple(self.layers), ENGINE=self.engine,
                              ENGINE_SHA256=sha256(self.engine.read_bytes()).hexdigest())
        pins.start()
        self.addCleanup(pins.stop)

    def test_exact_pinned_fds_and_cleanup(self):
        with gate.pinned_bundle(self.models) as bundle:
            fds = [x.fd for x in (*bundle.artifacts, bundle.engine)]
            self.assertEqual(len(fds), 5)
            self.assertFalse(bundle.production_qualified)
            self.assertEqual(os.pread(bundle.artifacts[2].fd, 4, 0), b"GGUF")
        for fd in fds:
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_same_size_digest_mismatch_no_handoff(self):
        self.weight.write_bytes(b"GGUFsynthetix")
        with self.assertRaises(ValueError), gate.pinned_bundle(self.models):
            self.fail("tampered weight handed off")

    def test_missing_symlink_and_fifo_rejected(self):
        self.weight.unlink()
        with self.assertRaises(OSError), gate.pinned_bundle(self.models):
            self.fail("missing weight handed off")
        self.weight.symlink_to("/dev/null")
        with self.assertRaises(OSError), gate.pinned_bundle(self.models):
            self.fail("symlink handed off")
        self.weight.unlink()
        os.mkfifo(self.weight)
        with self.assertRaises(ValueError), gate.pinned_bundle(self.models):
            self.fail("FIFO handed off")

    def test_engine_mismatch_and_non_executable(self):
        self.engine.chmod(0o400)
        with self.assertRaises(ValueError), gate.pinned_bundle(self.models):
            self.fail("nonexecutable engine")
        self.engine.chmod(0o700)
        self.engine.write_bytes(b"\x7fELFtamp ered")
        with self.assertRaises(ValueError), gate.pinned_bundle(self.models):
            self.fail("changed engine")

    def test_replacement_and_rehash_after_handoff(self):
        with self.assertRaises(ValueError):
            with gate.pinned_bundle(self.models):
                old = self.weight.with_suffix(".old")
                self.weight.rename(old)
                self.weight.write_bytes(old.read_bytes())
        with self.assertRaises(ValueError):
            with gate.pinned_bundle(self.models):
                self.weight.write_bytes(b"GGUFsynthetix")

    def test_tag_replacement_and_consumer_failure(self):
        with self.assertRaisesRegex(ValueError, "tag changed"):
            with gate.pinned_bundle(self.models):
                self.tag.rename(self.tag.with_suffix(".old"))
                self.tag.symlink_to(art.tag_target(self.digest))
        with self.assertRaisesRegex(RuntimeError, "consumer failed"):
            with gate.pinned_bundle(self.models) as bundle:
                fd = bundle.engine.fd
                raise RuntimeError("consumer failed")
        with self.assertRaises(OSError):
            os.fstat(fd)

    def test_exact_descriptors_and_root_policy(self):
        with patch.object(gate, "LAYERS", tuple(reversed(self.layers))):
            with self.assertRaises(ValueError), gate.pinned_bundle(self.models):
                self.fail("unexpected descriptors")
        alias = self.root/"alias"
        alias.symlink_to(self.models, target_is_directory=True)
        with self.assertRaises(ValueError), gate.pinned_bundle(alias):
            self.fail("symlink root")

class ObservedPinsTests(unittest.TestCase):
    def test_only_observed_nomic_identity(self):
        self.assertEqual(gate.MODEL, "nomic-embed-text:latest")
        self.assertEqual(gate.DIGEST, "0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f")
        self.assertEqual(sum(n for _, _, n in gate.LAYERS), 274302450)
        self.assertEqual(len(gate.LAYERS), 4)
        self.assertEqual(gate.MANIFEST_BYTES, 708)
