from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import os
import sys
import time
import unittest
from unittest.mock import patch

from nexus import library_knowledge_semantic_artifacts as gate
from nexus.library_media_translation_artifacts import Artifact

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_semantic_isolation as iso
sys.path.remove(str(SCRIPTS))


class IsolationContractTests(unittest.TestCase):
    def bundle(self):
        items=tuple(Artifact(str(path),i+10,(1,i,size,1,1),digest)
                    for i,(path,digest,size) in enumerate(iso.bundle_paths(gate)))
        return gate.Bundle(items[0],items[1:])

    def test_exact_private_mounts_and_no_engine_invocation(self):
        bundle=self.bundle()
        cmd=iso.sandbox_command("/tmp/nexus-semantic-host-fixture/decoy",bundle,hold=False)
        self.assertEqual(cmd[0],"/usr/bin/bwrap")
        for flag in ("--unshare-all","--disable-userns","--die-with-parent","--clearenv","--remount-ro"):
            self.assertIn(flag,cmd)
        self.assertEqual(cmd[cmd.index("--cap-drop")+1],"ALL")
        mounts=[(cmd[i+1],cmd[i+2]) for i,x in enumerate(cmd) if x=="--ro-bind-fd"]
        self.assertEqual(mounts,[(str(a.fd),str(p)) for a,(p,_,_) in
                                zip((bundle.engine,*bundle.artifacts),iso.bundle_paths(gate))])
        self.assertEqual(cmd[cmd.index("--")+1:],["/usr/bin/python3","-I","-S","/qualify/worker.py","--inside"])
        self.assertNotIn("/var/lib/ollama",cmd)
        self.assertNotIn("serve",cmd)
        self.assertEqual(iso.sandbox_command("/tmp/nexus-semantic-host-fixture/decoy",bundle,hold=True)[-1],"--hold")
        for wrong in (replace(bundle,engine=replace(bundle.engine,sha256="f"*64)),
                      replace(bundle,artifacts=bundle.artifacts[:-1]),
                      replace(bundle,artifacts=bundle.artifacts[::-1])):
            with self.assertRaises(RuntimeError):
                iso.sandbox_command("/tmp/nexus-semantic-host-fixture/decoy",wrong,hold=False)

    def test_manager_exact_identity_and_caps(self):
        path=iso.group_path(1000)
        record=iso.MANAGER|dict(InvocationID="a"*32,MainPID="42",ControlGroup=path,ActiveState="active")
        kw=dict(pid=42,invocation="a"*32,path=path)
        iso.manager_check(record,**kw)
        for key in record:
            with self.subTest(key=key),self.assertRaises(RuntimeError):
                iso.manager_check(record|{key:"wrong"},**kw)
        with self.assertRaises(RuntimeError):
            iso.manager_check(record,**(kw|{"invocation":""}))

    def test_ready_marker_exact_and_bounded(self):
        for data in (iso.READY,b"BAD\n",iso.READY+b"x",b""):
            with self.subTest(data=data):
                r,w=os.pipe()
                try:
                    os.write(w,data)
                finally:
                    os.close(w)
                with os.fdopen(r,"rb") as stream:
                    process=SimpleNamespace(stdout=stream)
                    if data==iso.READY:
                        iso.ready(process,lambda:False,time.monotonic()+1)
                    else:
                        with self.assertRaises(RuntimeError):
                            iso.ready(process,lambda:False,time.monotonic()+1)

    def test_revoke_before_launch_and_read(self):
        with patch.object(iso.subprocess,"Popen",side_effect=AssertionError("unexpected spawn")):
            with self.assertRaises(InterruptedError):
                iso.probe(None,None,None,lambda:True,hold=False,on_ready=lambda:None)
        with self.assertRaises(InterruptedError):
            iso.ready(None,lambda:True,time.monotonic()+1)
        with self.assertRaises(RuntimeError):
            iso.ready(None,lambda:False,time.monotonic()-1)

    def test_kernel_bounds_and_ceiling_denial(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            files={"cgroup.type":"domain","memory.max":str(iso.MEMORY),"memory.swap.max":"0",
                   "pids.max":str(iso.TASKS),"cpu.max":"100000 100000","cpu.max.burst":"0",
                   "memory.events":"max 0\noom 0\noom_kill 0\n","pids.events":"max 0\n",
                   "cpu.stat":"usage_usec 10\nthrottled_usec 0\nnr_throttled 0\n",
                   "memory.current":"100","memory.peak":"200","memory.swap.current":"0",
                   "pids.current":"1","pids.peak":"2"}
            for name,value in files.items():
                (root/name).write_text(value)
            # Imported dependency is available via prior module imports or the
            # explicit scripts path, just as when the supervisor executes.
            sys.path.insert(0,str(SCRIPTS))
            try:
                self.assertEqual(iso.snapshot(root).memory_peak,200)
                for name,bad in (("memory.max","max"),("pids.max","max"),("cpu.max","max 100000"),
                                 ("memory.events","max 1\noom 0\noom_kill 0\n"),
                                 ("memory.swap.current","1"),("pids.peak","65")):
                    (root/name).write_text(bad)
                    with self.subTest(name=name),self.assertRaises(RuntimeError):
                        iso.snapshot(root)
                    (root/name).write_text(files[name])
            finally:
                sys.path.remove(str(SCRIPTS))
