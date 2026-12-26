"""Resource acceptance parser and controls: fixture cgroup files, not enforcement."""
from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_acquisition_resources as r
sys.path.remove(str(SCRIPTS))


class ResourceTests(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path=Path(directory.name)
        self.values={
            "cgroup.type":"domain","memory.max":str(r.MEMORY),"memory.swap.max":"0",
            "pids.max":str(r.TASKS),"cpu.max":"50000 100000","cpu.max.burst":"0",
            "memory.events":"low 0\nhigh 0\nmax 0\noom 0\noom_kill 0\noom_group_kill 0\n",
            "pids.events":"max 0\n","cpu.stat":"usage_usec 150000\nnr_throttled 1\nthrottled_usec 25000\n",
            "memory.current":"40000000","memory.peak":"50000000","memory.swap.current":"0",
            "pids.current":"1","pids.peak":"18","cgroup.procs":"42\n",
        }
        for key,value in self.values.items():
            self.write(key,value)

    def write(self,key,value):
        (self.path/key).write_text(value.rstrip("\n")+"\n")

    def test_exact_kernel_profile_and_group_delta(self):
        before=r.snapshot(self.path)
        self.assertEqual(before.memory_peak,50000000)
        self.write("cpu.stat","usage_usec 350000\nnr_throttled 3\nthrottled_usec 75000")
        self.write("memory.peak","60000000")
        self.write("pids.peak","24")
        result=r.delta(before,r.snapshot(self.path))
        self.assertEqual(result,{"job_cpu_usec":200000,"throttled_usec":50000,
            "throttled_periods":2,"group_memory_peak_bytes":60000000,"group_tasks_peak":24,
            "group_swap_current_bytes":0})
        r.singleton(self.path,42)

    def test_every_kernel_cap_required(self):
        for name,value in (("memory.max","max"),("memory.swap.max","max"),
                           ("pids.max","65"),("cpu.max","max 100000"),
                           ("cpu.max.burst","1"),("cgroup.type","threaded")):
            with self.subTest(name=name):
                self.write(name,value)
                with self.assertRaises(RuntimeError):
                    r.snapshot(self.path)
                self.write(name,self.values[name])

    def test_resource_events_and_excess_refused(self):
        bad=(("memory.events","max 1\noom 0\noom_kill 0"),
             ("memory.events","max 0\noom 1\noom_kill 1"),
             ("pids.events","max 1"),("memory.peak",str(r.MEMORY+1)),
             ("pids.peak",str(r.TASKS+1)),("memory.swap.current","1"))
        for name,value in bad:
            with self.subTest(name=name,value=value):
                self.write(name,value)
                with self.assertRaises(RuntimeError):
                    r.snapshot(self.path)
                self.write(name,self.values[name])

    def test_missing_or_malformed_evidence_refused(self):
        (self.path/"pids.peak").unlink()
        with self.assertRaises(FileNotFoundError):
            r.snapshot(self.path)
        self.write("pids.peak","1")
        self.write("memory.events","max 0\nmax 1\noom 0\noom_kill 0")
        with self.assertRaises(RuntimeError):
            r.snapshot(self.path)

    def test_active_member_and_residue_checks(self):
        self.write("cgroup.procs","42\n43\n44")
        r.active_members(self.path,42,43,44)
        with self.assertRaises(RuntimeError):
            r.active_members(self.path,42,43,45)
        with self.assertRaises(RuntimeError):
            r.singleton(self.path,42)
        self.write("cgroup.procs","42")
        (self.path/"nested").mkdir()
        with self.assertRaises(RuntimeError):
            r.singleton(self.path,42)

    def test_counter_regressions_and_no_cpu_activity_refused(self):
        start=r.snapshot(self.path)
        for end in (start,replace(start,cpu_usage_usec=start.cpu_usage_usec+1,memory_peak=1),
                    replace(start,cpu_usage_usec=start.cpu_usage_usec+1,cpu_throttled_periods=0)):
            with self.assertRaises(RuntimeError):
                r.delta(start,end)

    def test_manager_and_cgroup_identity_exact(self):
        uid=1000
        path=f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{r.UNIT}"
        args=dict(uid=uid,pid=42,invocation="a"*32,cgroup=path)
        record={**r.MANAGER,"InvocationID":"a"*32,"MainPID":"42",
                "ControlGroup":path,"ActiveState":"active"}
        self.assertEqual(r.unified_path("0::"+path+"\n",uid),path)
        r.manager_binding(record,**args)
        for key,value in (("InvocationID","b"*32),("MainPID","41"),("ControlGroup","/"),
                          ("ActiveState","inactive"),("KillMode","process"),
                          ("RuntimeMaxUSec","infinity"),("NoNewPrivileges","no")):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                r.manager_binding(dict(record,**{key:value}),**args)
        for text in ("0::/", "0::"+path+"/nested", "1:cpu:/\n0::"+path):
            with self.assertRaises(RuntimeError):
                r.unified_path(text,uid)


if __name__=="__main__":
    unittest.main()
