import base64
from contextlib import closing
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from nexus import library_media_translation_progress as progress
from nexus import library_media_translation_ollama as ollama
from nexus.library_media_translation_worker import Response

PATH = Path(__file__).resolve().parents[3]/"scripts/qualify_library_media_translation_native.py"
spec = importlib.util.spec_from_file_location("native_translation_queue_test", PATH)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


class NativeQueueTests(unittest.TestCase):
    def test_host_and_inner_fixture_exact_wire(self):
        source, kw = script.fixture_inputs("a"*64, multi=True)
        plan = progress.plan(source, **kw)
        self.assertEqual([(b.first,b.count) for b in plan.batches],[(1,4),(5,1)])
        for i,batch in enumerate(plan.batches):
            inner, args = script.fixture_inputs("a"*64,multi=True,batch=i)
            self.assertEqual(inner,batch.source)
            self.assertEqual(ollama.prepare(inner,**args).wire_sha256,batch.wire_sha256)

    def read(self, code, *, stop=None, on_sent=lambda: None):
        proc = subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.PIPE)
        try:
            return script.receive_batch(proc,stop or (lambda:False),time.monotonic()+3,on_sent)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)
            proc.stdout.close()

    def test_real_pipe_valid_and_malformed(self):
        frame = b"REQUEST_SENT\nRESULT "+b"a"*64+b" 200 "+base64.b64encode(b'{}')+b"\n"
        observed=[]
        self.assertEqual(self.read("import os; os.write(1,"+repr(frame)+")",
                                   on_sent=lambda:observed.append(1)),("a"*64,200,b"{}"))
        self.assertEqual(observed,[1])
        for data in (frame.replace(b"200",b"500"),frame[13:],frame+b"extra\n",
                     frame.replace(b"e30=",b"!"),b"REQUEST_SENT\n"+b"x"*script.MAX_FRAME):
            with self.subTest(size=len(data)), self.assertRaises((RuntimeError,ValueError)):
                self.read("import os; os.write(1,"+repr(data[:1000])+")" if len(data) < 1000 else
                          "import os; os.write(1,b'REQUEST_SENT\\n'+b'x'*"+str(script.MAX_FRAME)+")")

    def test_pipe_cancel_after_send(self):
        stopped=[]
        with self.assertRaises(InterruptedError):
            self.read("import os,time; os.write(1,b'REQUEST_SENT\\n'); time.sleep(10)",
                      stop=lambda:bool(stopped),on_sent=lambda:stopped.append(True))
        self.assertEqual(stopped,[True])

    def test_supervisor_kills_and_reaps_actual_child(self):
        source, kw = script.fixture_inputs("a"*64,multi=True,batch=0)
        prepared = ollama.prepare(source,**kw)
        children=[]
        stopped=[]
        actual_popen=subprocess.Popen
        def spawn(*args,**kwargs):
            child=actual_popen([sys.executable,"-c",
                "import os,time; os.write(1,b'REQUEST_SENT\\n'); time.sleep(30)"],
                stdout=subprocess.PIPE)
            children.append(child)
            return child
        group_path=Path("/proc/self/cgroup").read_text().strip().removeprefix("0::")
        def cleaned(_):
            self.assertIsNotNone(children[0].poll())
            self.assertLess(children[0].returncode,0)
        with patch.object(script,"sandbox_command",return_value=[]), \
             patch.object(script.subprocess,"Popen",side_effect=spawn), \
             patch.object(script,"group_path",return_value=group_path), \
             patch.object(script,"wait_empty_group",side_effect=cleaned):
            with self.assertRaises(InterruptedError):
                script.native_batch(None,99,"a"*64,(),None,0,prepared,
                    lambda:bool(stopped),time.monotonic()+5,lambda:stopped.append(True))
        self.assertEqual(stopped,[True])

    def test_coordinator_reopens_and_resumes_only_missing(self):
        seen=[]
        def native(_decoy,_fd,_digest,_artifacts,_group,index,prepared,stop,_deadline,on_sent):
            seen.append(index)
            on_sent()
            if stop():
                raise InterruptedError("fixture interrupted")
            texts = (["Leia o livro, Alice.","O trem sai às sete.","Alice lê o livro.","O trem está aqui."]
                     if index==0 else ["Sete livros."])
            envelope=json.dumps(dict(model=ollama.MODEL,done=True,done_reason="stop",
                prompt_eval_count=100,eval_count=50,response=json.dumps({"translations":[
                    {"index":i,"text":text} for i,text in enumerate(texts,1)]}))).encode()
            return Response(prepared.wire_sha256,200,envelope)
        with tempfile.TemporaryDirectory() as tmp, patch.object(script,"native_batch",side_effect=native), \
             patch.object(script,"wait_empty_group"), patch.object(script,"snapshot"), patch("builtins.print"):
            root=Path(tmp)
            script.run_queue_fixture(root,root/"decoy",99,"a"*64,(),root)
            import sqlite3
            with closing(sqlite3.connect(root/"queue/progress.sqlite")) as db:
                self.assertEqual(db.execute("SELECT completed FROM media_translation_jobs").fetchone(),(2,))
            self.assertEqual(seen,[0,1,1])


if __name__ == "__main__":
    unittest.main()
