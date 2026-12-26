"""R6 resource evidence parsers and actual process/Guardian fixture qualification."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_seeding_resources as r
sys.path.remove(str(SCRIPTS))


class SeedingResourceTests(unittest.TestCase):
    def test_exact_unit_identity_and_policy(self):
        uid=1000
        path=r.group_path(uid)
        invocation="a"*32
        record={**r.MANAGER,"InvocationID":invocation,"MainPID":"42",
                "ControlGroup":path,"ActiveState":"active"}
        self.assertEqual(r.bind_group(uid,"0::"+path+"\n"),path)
        r.manager_binding(record,uid,42,invocation)
        for key,value in (("InvocationID","b"*32),("MainPID","43"),
                          ("ControlGroup",path+"/nested"),("ActiveState","inactive"),
                          ("MemoryMax","infinity"),("MemorySwapMax","infinity"),
                          ("TasksMax","65"),("CPUQuotaPerSecUSec","1s"),
                          ("RuntimeMaxUSec","infinity"),("KillMode","process"),
                          ("NoNewPrivileges","no")):
            with self.subTest(key=key),self.assertRaises(RuntimeError):
                r.manager_binding(dict(record,**{key:value}),uid,42,invocation)
        for value in ("0::/","0::"+path+"/nested","1:cpu:/\n0::"+path):
            with self.subTest(value=value),self.assertRaises(RuntimeError):
                r.bind_group(uid,value)
        with self.assertRaises(RuntimeError):
            r.group_path(0)

    def test_live_members_require_only_supervisor_and_child(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            procs=path/"cgroup.procs"
            with patch.object(r,"snapshot") as snapshot:
                procs.write_text("42\n43\n")
                r.members(path,42,43)
                snapshot.assert_called_once_with(path)
                for value in ("42\n","42\n44\n","42\n43\n44\n"):
                    procs.write_text(value)
                    with self.subTest(value=value),self.assertRaises(RuntimeError):
                        r.members(path,42,43)
                procs.write_text("42\n43\n")
                (path/"nested").mkdir()
                with self.assertRaises(RuntimeError):
                    r.members(path,42,43)

    def test_launcher_refuses_existing_unit_without_start_or_stop(self):
        with patch.object(r.os,"getuid",return_value=1000),patch.object(r,"listed",return_value=True), \
             patch.object(r.subprocess,"run") as run:
            with self.assertRaisesRegex(RuntimeError,"already active"):
                r.launch()
            run.assert_not_called()

    def test_manager_mismatch_refuses_namespace_entry(self):
        with patch.object(r.os,"getuid",return_value=1000), \
             patch.object(r,"bind_group",return_value=r.group_path(1000)), \
             patch.object(r.subprocess,"check_output",return_value="MainPID=1\n"), \
             patch.object(r.os,"execve") as execute:
            with self.assertRaises(RuntimeError):
                r.service()
            execute.assert_not_called()

    def test_route_parser_accepts_empty_and_kernel_local_prefixes(self):
        self.assertEqual(r.validate_ipv4_routes("[]\n"),0)
        local={"type":"local","dst":"127.0.0.1","dev":"lo","table":"local",
               "protocol":"kernel","scope":"host","prefsrc":"127.0.0.1","flags":[]}
        loop={"dst":"127.0.0.0/8","dev":"lo","protocol":"kernel",
              "scope":"link","flags":["linkdown"]}
        self.assertEqual(r.validate_ipv4_routes(json.dumps([local,loop])),2)

    def test_route_parser_fails_closed_on_external_gateway_and_malformed_rows(self):
        base={"dst":"127.0.0.0/8","dev":"lo","protocol":"kernel","scope":"link"}
        bad=({"dev":"eth0"},{"dst":"default"},{"dst":"0.0.0.0/0"},
             {"dst":"10.0.0.0/8"},{"dst":"126.0.0.0/7"},{"gateway":"127.0.0.1"},
             {"dst":"127.1.0.1/8"},{"dst":"127.0.0.0/0.0.0.1"},{"nexthops":[]},{"nhid":1},{"encap":{}},
             {"table":"100"},{"protocol":"static"},{"scope":"global"},
             {"prefsrc":"10.0.0.1"},{"flags":["onlink"]},{"metric":True},
             {"type":"blackhole"},{"dst":7})
        for changes in bad:
            with self.subTest(changes=changes),self.assertRaises(RuntimeError):
                r.validate_ipv4_routes(json.dumps([dict(base,**changes)]))
        for text in ("", "unexpected", "{}", "[null]", "[[]]",
                     '[{"dst":"127.0.0.1","dst":"127.0.0.2","dev":"lo"}]',
                     json.dumps([base]*33)," "*65537):
            with self.subTest(text=text[:60]),self.assertRaises(RuntimeError):
                r.validate_ipv4_routes(text)

    def test_netlink_query_exact_locked_namespace_and_failure(self):
        with patch.object(r,"check_namespace") as identity, \
             patch.object(r.subprocess,"check_output",return_value="[]") as query:
            self.assertEqual(r.read_ipv4_routes(),0)
            self.assertEqual(identity.call_count,2)
            query.assert_called_once_with(
                ["/usr/bin/ip","-j","-4","route","show","table","all"],
                text=True,timeout=5,env={"LC_ALL":"C","PATH":"/usr/bin:/bin"},
                stderr=subprocess.DEVNULL)
        for error in (FileNotFoundError(),subprocess.TimeoutExpired("ip",5),
                      subprocess.CalledProcessError(2,"ip")):
            with self.subTest(error=type(error).__name__),patch.object(r,"check_namespace"), \
                 patch.object(r.subprocess,"check_output",side_effect=error):
                with self.assertRaises(RuntimeError):
                    r.read_ipv4_routes()
        with patch.object(r,"check_namespace",side_effect=RuntimeError("wrong namespace")), \
             patch.object(r.subprocess,"check_output") as query:
            with self.assertRaises(RuntimeError):
                r.read_ipv4_routes()
            query.assert_not_called()

    def test_no_new_privileges_exact_unique_value(self):
        for value in ("NoNewPrivs:\t1\n","NoNewPrivs: 1\n"):
            r.no_new_privileges(value)
        for value in ("","NoNewPrivs: 0","NoNewPrivs: 1\nNoNewPrivs: 1",
                      "NoNewPrivs: 10"):
            with self.subTest(value=value),self.assertRaises(RuntimeError):
                r.no_new_privileges(value)

    def test_private_root_never_reuses_existing_storage(self):
        with tempfile.TemporaryDirectory(prefix="nexus-seeding-r6-") as directory:
            root=Path(directory).resolve()
            sentinel=root/"sentinel"
            sentinel.write_bytes(b"preserve")
            with self.assertRaisesRegex(RuntimeError,"empty fixture"):
                r.qualify(root)
            self.assertEqual(sentinel.read_bytes(),b"preserve")

    def test_real_cross_process_stop_crash_contention_and_recovery(self):
        result=subprocess.run([sys.executable,str(SCRIPTS/"qualify_library_seeding_resources.py"),
                               "--fixture-only"],capture_output=True,text=True,timeout=45)
        self.assertEqual(result.returncode,0,result.stdout+"\n"+result.stderr)
        for expected in ("unauthorized peer received zero bytes",
                         "live competing upload and recovery blocked",
                         "cross-process Guardian STOP","sender SIGKILL and process reaped",
                         "passive recovery, new approval, exact replay and cumulative quota",
                         "original preserved; Guardian audit",
                         "cgroup and namespace not qualified",
                         "=== V1.2.5 R6 LOCAL FIXTURE PASS ==="):
            self.assertIn(expected,result.stdout)
        self.assertNotIn("RESOURCE QUALIFICATION PASS",result.stdout)


if __name__=="__main__":
    unittest.main()
