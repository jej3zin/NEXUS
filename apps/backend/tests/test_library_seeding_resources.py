"""R6 resource evidence parsers and actual process/Guardian fixture qualification."""
from pathlib import Path
from ipaddress import IPv4Address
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

    @staticmethod
    def route(interface="lo", destination="127.0.0.0", gateway="0.0.0.0",
              mask="255.0.0.0", flags="0001"):
        def native(value):
            return int(IPv4Address(value)).to_bytes(4,sys.byteorder).hex().upper()
        return f"{interface} {native(destination)} {native(gateway)} {flags} 0 0 0 {native(mask)} 0 0 0"

    def test_route_parser_accepts_only_whitespace_and_local_prefix(self):
        header="Iface\tDestination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT  "
        self.assertEqual(r.validate_ipv4_routes(header+"\n"),0)
        self.assertEqual(r.validate_ipv4_routes(header+"\n \t\n\n"),0)
        local=self.route()
        host=self.route(destination="127.0.0.1",mask="255.255.255.255")
        self.assertEqual(r.validate_ipv4_routes(header+"\n"+local+"\n"+host+"\n"),2)

    def test_route_parser_fails_closed_on_external_gateway_and_malformed_rows(self):
        header="Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\n"
        bad=(self.route(interface="eth0"),
             self.route(destination="0.0.0.0",mask="0.0.0.0"),
             self.route(destination="10.0.0.0"),
             self.route(mask="254.0.0.0",destination="126.0.0.0"),
             self.route(gateway="127.0.0.1"),self.route(flags="0003"),
             self.route(mask="255.0.255.0"),self.route(mask="0.255.255.255"),
             self.route(destination="127.1.0.1"),
             self.route(flags="bad!"),self.route()+" extra",
             "lo truncated",header.strip())
        for row in bad:
            with self.subTest(row=row),self.assertRaises(RuntimeError):
                r.validate_ipv4_routes(header+row+"\n")
        for text in ("", "unexpected", "Iface Destination"):
            with self.subTest(text=text),self.assertRaises(RuntimeError):
                r.validate_ipv4_routes(text)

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
