import copy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus import library_media_tools as m

GOOD={"streams":[{"index":0,"codec_name":"pcm_s16le","codec_type":"audio",
                  "sample_rate":"16000","channels":1},
                 {"index":1,"codec_name":"subrip","codec_type":"subtitle"}],
      "format":{"format_name":"matroska,webm","duration":"2.000000","size":"1234"}}


class MediaToolsTests(unittest.TestCase):
    def test_probe_exact_and_optional_empty_sections(self):
        for extra in ({},{"programs":[]},{"stream_groups":[]},{"programs":[],"stream_groups":[]}):
            m.validate_probe(json.dumps({**GOOD,**extra}).encode(),size=1234)
        for size in (0,True,1235,m.MAX_FIXTURE+1):
            with self.subTest(size=size),self.assertRaises(ValueError):
                m.validate_probe(json.dumps(GOOD).encode(),size=size)

    def test_probe_refuses_extra_types_and_invalid_json(self):
        cases=[b"",b"x",b'{"streams":[],"streams":[]}',b"x"*(m.MAX_PROBE+1)]
        for path,value in (
            (("streams",0,"index"),False),(("streams",0,"channels"),True),
            (("streams",0,"sample_rate"),"48000"),(("streams",1,"codec_name"),"ass"),
            (("streams",1,"index"),2),(("format","duration"),"3.000000"),
            (("format","format_name"),"mp4"),(("programs",),[{}]),
            (("extra",),[]),
        ):
            data=copy.deepcopy(GOOD)
            target=data
            for part in path[:-1]:
                target=target[part]
            target[path[-1]]=value
            cases.append(json.dumps(data).encode())
        for i,raw in enumerate(cases):
            with self.subTest(i=i),self.assertRaises(ValueError):
                m.validate_probe(raw,size=1234)

    def test_bounded_streams_and_failure_reap(self):
        real=subprocess.Popen
        for code,expected in (
            ("import os; os.write(1,b'x'*10000)",ValueError),
            ("import os; os.write(2,b'x'*30000)",ValueError),
            ("raise SystemExit(5)",RuntimeError),
            ("import time; time.sleep(5)",TimeoutError),
        ):
            processes=[]
            def launch(argv,**kw):
                p=real((sys.executable,"-c",code),**kw)
                processes.append(p)
                return p
            with TemporaryDirectory() as tmp,patch.object(m.subprocess,"Popen",side_effect=launch):
                with self.subTest(expected=expected),self.assertRaises(expected):
                    m._run((m.FFMPEG,"-version"),cwd=tmp,maximum=1024,cancelled=lambda:False,timeout=1)
            self.assertEqual(len(processes),1)
            self.assertIsNotNone(processes[0].returncode)

    def test_cancel_before_launch(self):
        with patch.object(m.subprocess,"Popen",side_effect=AssertionError("Unexpected launch")):
            with self.assertRaises(InterruptedError):
                m._run((m.FFMPEG,"-version"),cwd="/tmp",maximum=1024,cancelled=lambda:True)

    def test_requires_private_empty_directory(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"existing").write_bytes(b"preserve")
            with self.assertRaises(PermissionError):
                m.qualify_fixture(root,cancelled=lambda:False)
            self.assertEqual((root/"existing").read_bytes(),b"preserve")

    @unittest.skipUnless(all(os.access(path,os.X_OK) for path in (m.FFMPEG,m.FFPROBE)),
                         "Optional installed FFmpeg/FFprobe native fixture gate")
    def test_real_synthetic_extraction_no_original_change(self):
        with TemporaryDirectory() as tmp:
            result=m.qualify_fixture(Path(tmp),cancelled=lambda:False)
            self.assertEqual(result.samples,32000)
            self.assertEqual(result.cues,2)
            self.assertFalse(result.production_qualified)
            from hashlib import sha256
            self.assertEqual(result.audio_sha256,sha256(m.PCM).hexdigest())
            self.assertEqual((Path(tmp)/"source.srt").read_bytes(),m.SRT)


if __name__=="__main__":
    unittest.main()
