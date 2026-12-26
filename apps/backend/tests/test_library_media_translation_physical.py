"""R7b fixture tests: volume discovery substituted, never physical claim."""
from contextlib import contextmanager, ExitStack, closing
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nexus import library_acquisition_storage as storage
from nexus import library_media_store as media
from nexus import library_volume_handle as volume_handle
from nexus import library_media_subtitles as subtitles
from nexus import library_media_translation_ollama as ollama
from nexus.library_media_translation_worker import Response

PATH = Path(__file__).resolve().parents[3]/"scripts/qualify_library_media_translation_native.py"
spec = importlib.util.spec_from_file_location("native_translation_physical_test",PATH)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)
UUID = "808244f3-573c-4993-8c38-910e7080de2f"
NAME = "nexus-r7b-"+"a"*32


class PhysicalFixtureTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)

    def create(self):
        return script.fresh_fixture_dirs(self.fd,UUID,str(self.root),NAME)

    @contextmanager
    def substitutes(self):
        @contextmanager
        def pin(uuid,mountpoint):
            self.assertEqual((uuid,mountpoint),(UUID,str(self.root)))
            fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                yield fd
            finally:
                os.close(fd)
        with ExitStack() as stack:
            for module,name,value in (
                    (media,"pin_volume",pin),(volume_handle,"pin_volume",pin),
                    (storage,"mount_id_matches",lambda fd,path:path==self.root),
                    (storage,"inspect_volume",lambda *_:{"status":"available"})):
                stack.enter_context(patch.object(module,name,value))
            yield

    def test_fresh_leaves_and_existing_files_preserved(self):
        library=self.root/"Library"
        library.mkdir(mode=0o700)
        sentinel=library/"existing.txt"
        sentinel.write_bytes(b"leave unchanged")
        scope=self.create()
        self.assertEqual((self.root/scope.source_root).stat().st_mode & 0o777,0o700)
        self.assertEqual((self.root/scope.store_root).stat().st_mode & 0o777,0o700)
        with self.assertRaises(FileExistsError):
            self.create()
        self.assertEqual(sentinel.read_bytes(),b"leave unchanged")

    def test_symlink_parent_and_unsafe_mode_rejected(self):
        elsewhere=self.root/"outside"
        elsewhere.mkdir(mode=0o700)
        (self.root/"Library").symlink_to(elsewhere)
        with self.assertRaises(OSError):
            self.create()
        self.assertEqual(list(elsewhere.iterdir()),[])
        (self.root/"Library").unlink()
        (self.root/"Library").mkdir(mode=0o700)
        (self.root/"Library").chmod(0o777)
        with self.assertRaises(RuntimeError):
            self.create()
        self.assertEqual(list((self.root/"Library").iterdir()),[])

    def test_wrong_mount_or_uuid_refused_before_write(self):
        for record in ((self.root, "a"*36, str(self.root)),
                       (self.root,UUID,str(self.root/"different"))):
            with patch.dict(sys.modules,{"qualify_library_torrent_job":
                    SimpleNamespace(physical_volume=lambda _:record)}):
                with self.assertRaises(RuntimeError):
                    script.physical_target(str(self.root),UUID)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_queue_review_and_sidecar_real_files_mock_native(self):
        scope=self.create()
        root=(self.root/scope.source_root).parent
        seen=[]
        def native(_decoy,_fd,_digest,_artifacts,_group,index,prepared,stop,_deadline,on_sent):
            seen.append(index)
            on_sent()
            if stop():
                raise InterruptedError("fixture interrupted")
            texts=(["Leia o livro, Alice.","O trem parte às sete.","Alice leu o livro.",
                    "O trem está aqui."] if index==0 else ["Sete livros."])
            raw=json.dumps(dict(model=ollama.MODEL,done=True,done_reason="stop",
                prompt_eval_count=100,eval_count=50,response=json.dumps({"translations":[
                    {"index":i,"text":text} for i,text in enumerate(texts,1)]}))).encode()
            return Response(prepared.wire_sha256,200,raw)
        with self.substitutes(), patch.object(script,"native_batch",side_effect=native), \
             patch.object(script,"wait_empty_group"),patch.object(script,"snapshot"),patch("builtins.print"):
            script.run_queue_fixture(root,self.root/"decoy",99,"a"*64,(),self.root,
                                     physical_scope=scope)
        self.assertEqual(seen,[0,1,1])
        original=self.root/scope.source_root/"fixture.srt"
        expected,_=script.fixture_inputs("a"*64,multi=True)
        self.assertEqual(original.read_bytes(),expected)
        versions=list((self.root/scope.store_root).iterdir())
        self.assertEqual(len(versions),1)
        cues=subtitles.parse_srt((versions[0]/"subtitle.srt").read_bytes())
        self.assertEqual(cues[2].text,"Alice lê o livro.")
        manifest=json.loads((versions[0]/"manifest.json").read_bytes())
        self.assertEqual(manifest["schema"],2)
        self.assertTrue(manifest["review_required"])
        with closing(sqlite3.connect(root/"queue/progress.sqlite")) as db:
            self.assertEqual(db.execute("SELECT completed FROM media_translation_jobs").fetchone(),(2,))
        # No existing original can ever be replaced by fixture initialization.
        with self.substitutes(), self.assertRaises(FileExistsError):
            script.write_physical_source(scope,b"changed")
        self.assertEqual(original.read_bytes(),expected)


if __name__ == "__main__":
    unittest.main()
