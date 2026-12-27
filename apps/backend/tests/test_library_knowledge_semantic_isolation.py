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

    def test_real_guardian_probe_sequence_and_stale_epoch(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from nexus.guardian import Policy, RuntimeGuardian
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            decoy=root/"private.txt"
            decoy.write_bytes(b"private synthetic decoy")
            guardian=RuntimeGuardian(root/"guardian.sqlite",
                Policy(allowed=frozenset({"guardian.stop","guardian.resume"})))
            original_probe=iso.probe
            initial_epoch=guardian.epoch
            events=[]
            def simulated_probe(decoy,bundle,group,stop,*,hold,on_ready):
                events.append((hold,guardian.status()["stopped"],stop()))
                if stop():
                    # Exercise the actual pre-spawn fail-closed guard.
                    return original_probe(decoy,bundle,group,stop,hold=hold,on_ready=on_ready)
                on_ready()
                if stop():
                    raise InterruptedError("Held fixture revoked")
            with patch.object(iso,"probe",side_effect=simulated_probe), \
                 patch.object(iso.subprocess,"Popen",side_effect=AssertionError("Unexpected native spawn")), \
                 redirect_stdout(StringIO()):
                iso.probe_sequence(guardian,decoy,None,None)
            self.assertEqual(events,[(False,False,False),(True,False,False),
                                     (False,True,True),(False,False,True)])
            self.assertFalse(guardian.status()["stopped"])
            self.assertNotEqual(guardian.epoch,initial_epoch)
            self.assertTrue(guardian.audit(action="guardian.stop"))
            self.assertTrue(guardian.audit(action="guardian.resume"))
            self.assertEqual(decoy.read_bytes(),b"private synthetic decoy")

    def test_probe_sequence_rejects_uninterrupted_hold(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from nexus.guardian import Policy, RuntimeGuardian
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            guardian=RuntimeGuardian(root/"guardian.sqlite",
                Policy(allowed=frozenset({"guardian.stop","guardian.resume"})))
            with patch.object(iso,"probe",return_value=None), redirect_stdout(StringIO()):
                with self.assertRaisesRegex(RuntimeError,"did not interrupt"):
                    iso.probe_sequence(guardian,root/"decoy",None,None)

    def test_real_guardian_and_local_probe_process_cleanup(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from nexus.guardian import Policy, RuntimeGuardian
        import subprocess

        # Real subprocess and Guardian, substituted sandbox/cgroup controls;
        # this is not evidence of native systemd or namespace isolation.
        with TemporaryDirectory() as tmp, open(os.devnull,"rb") as source:
            root=Path(tmp)
            decoy=root/"private.txt"
            decoy.write_bytes(b"private synthetic decoy")
            guardian=RuntimeGuardian(root/"guardian.sqlite",
                Policy(allowed=frozenset({"guardian.stop","guardian.resume"})))
            bundle=SimpleNamespace(engine=SimpleNamespace(fd=source.fileno()),artifacts=())
            group=root/"group"
            group.mkdir()
            cgroup=Path("/proc/self/cgroup").read_text().strip()
            if not cgroup.startswith("0::") or "\n" in cgroup:
                self.skipTest("Unified cgroup v2 required for local subprocess fixture")
            release=root/"release"
            children=[]
            popen=subprocess.Popen
            def command(decoy,bundle,*,hold):
                body="import time; print('ARTIFACT_PROBE_READY',flush=True)"
                if hold:
                    body+="; time.sleep(30)"
                else:
                    # Keep the child observable until the supervisor sees READY.
                    body+=f"\nfrom pathlib import Path\nwhile not Path({str(release)!r}).exists(): time.sleep(0.01)"
                return [sys.executable,"-I","-S","-c",body]
            def spawn(*args,**kwargs):
                process=popen(*args,**kwargs)
                children.append(process)
                (group/"cgroup.procs").write_text(str(process.pid))
                return process
            def no_live_children(_):
                self.assertTrue(all(p.poll() is not None for p in children))
            def sample(_):
                if len(children)==1:
                    release.touch()
            try:
                with patch.object(iso,"sandbox_command",side_effect=command), \
                     patch.object(iso,"group_path",return_value=cgroup[3:]), \
                     patch.object(iso,"snapshot",side_effect=sample), \
                     patch.object(iso,"wait_empty",side_effect=no_live_children), \
                     patch.object(iso.subprocess,"Popen",side_effect=spawn), \
                     redirect_stdout(StringIO()):
                    iso.probe_sequence(guardian,decoy,bundle,group)
                self.assertEqual(len(children),2)
                self.assertEqual(children[0].returncode,0)
                self.assertEqual(children[1].returncode,-9)
                self.assertTrue(all(p.stdout.closed for p in children))
            finally:
                for child in children:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)
                    if child.stdout:
                        child.stdout.close()
