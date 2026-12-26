import importlib
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    harness = importlib.import_module("qualify_library_torrent_isolation")
finally:
    sys.path.remove(str(SCRIPTS))


def spec():
    return {"outer_netns": "net:[123]", "tcp4": 12345, "tcp6": None, "udp4": 12346,
            "unix_path": "/tmp/fake.sock", "unix_abstract": "\0fake",
            "canary": "/tmp/private", "size": len(harness.DATA),
            "metadata": harness.META.hex(), "sha256": harness.DIGEST}


def report(s):
    return {"netns": "net:[456]", "sha256": harness.DIGEST, "tcp4": True,
            "tcp6": s["tcp6"] is not None, "udp4_probe": True, "unix_path": True,
            "unix_abstract": True, "private_path": True, "environment": True,
            "raw_denied": True, "nested_userns_denied": True, "descriptor_inventory": True}


class IsolationPlanTests(unittest.TestCase):
    def test_command_requires_separate_namespaces_minimal_mounts(self):
        cmd = harness.build_command(Path("/tmp/fixture/destination"), spec())
        for flag in ("--unshare-user", "--unshare-net", "--unshare-pid", "--disable-userns",
                     "--die-with-parent", "--new-session", "--clearenv"):
            self.assertIn(flag, cmd)
        self.assertNotIn("--share-net", cmd)
        self.assertEqual(cmd[cmd.index("--cap-drop") + 1], "ALL")
        self.assertEqual(cmd.count("--bind"), 1)
        self.assertEqual(cmd[cmd.index("--bind") + 1:cmd.index("--bind") + 3],
                         ["/tmp/fixture/destination", "/destination"])
        self.assertNotIn("/home", cmd)
        self.assertNotIn("/run", cmd)
        self.assertNotIn("/etc", cmd)
        self.assertIn("-I", cmd)

    def test_report_must_be_exact(self):
        s = spec()
        valid = report(s)
        self.assertEqual(harness.validate_report(json.dumps(valid), s), valid)
        for field, value in (("netns", s["outer_netns"]), ("tcp4", 1),
                             ("udp4_probe", False), ("sha256", "bad"),
                             ("tcp6", True), ("extra", True)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                harness.validate_report(json.dumps({**valid, field: value}), s)
        with self.assertRaises(ValueError):
            harness.validate_report(json.dumps({k:v for k,v in valid.items() if k != "raw_denied"}), s)

    def test_live_tcp_and_udp_decoys_detect_traffic(self):
        # Named Unix socket creation is unavailable in this executor. Physical
        # qualification requires all outer Unix decoys as well.
        for family in ("tcp", "udp"):
            with self.subTest(family=family), tempfile.TemporaryDirectory() as tmp:
                d = harness.Decoys(Path(tmp))
                try:
                    if family == "tcp":
                        endpoint = d.stream(socket.AF_INET, ("127.0.0.1", 0))
                        d.assert_quiet()
                        with socket.create_connection(endpoint, timeout=1):
                            with self.assertRaises(AssertionError):
                                d.assert_quiet()
                    else:
                        server = d.new_socket(socket.AF_INET, socket.SOCK_DGRAM)
                        server.bind(("127.0.0.1", 0))
                        d.sockets.append(server)
                        d.assert_quiet()
                        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                            client.sendto(b"test", server.getsockname())
                        with self.assertRaises(AssertionError):
                            d.assert_quiet()
                finally:
                    d.stack.close()


class SeparateProcessTransportTests(unittest.TestCase):
    def test_real_child_stdio_socket_guarded_transfer_simulated_engine(self):
        # This tests the controller and inherited anonymous socket in a separate
        # process, NOT the inner sandbox, native engine or physical decoys.
        class SyntheticDecoys:
            def spec(self):
                return spec()
            def assert_quiet(self):
                pass

        def command(destination, s):
            code = r"""
import json, socket, struct, sys
from pathlib import Path
hash_bytes = bytes.fromhex(sys.argv[1])
s = socket.socket(fileno=0)
def exact(n):
    data = bytearray()
    while len(data) < n:
        part = s.recv(n-len(data))
        if not part: raise EOFError()
        data.extend(part)
    return bytes(data)
s.settimeout(4)
s.sendall(b'\x13BitTorrent protocol' + bytes(8) + hash_bytes + bytes(20))
exact(68)
exact(6)
s.sendall(struct.pack('>IB', 1, 2))
assert exact(5) == struct.pack('>IB', 1, 1)
data = bytearray()
for i in range(4):
    s.sendall(struct.pack('>IBIII', 13, 6, i, 0, 16384))
    assert exact(13) == struct.pack('>IBII', 16393, 7, i, 0)
    data.extend(exact(16384))
Path(sys.argv[2], 'fixture.bin').write_bytes(data)
s.shutdown(socket.SHUT_WR)
assert not s.recv(1)
s.close()
print(sys.argv[3])
"""
            return [sys.executable, "-c", code, harness.MANIFEST.info_hash.hex(),
                    str(destination), json.dumps(report(s))]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(harness, "build_command", side_effect=command):
                actual = harness.exercise_worker(Path(tmp), SyntheticDecoys())
            self.assertEqual(actual["sha256"], harness.DIGEST)


if __name__ == "__main__":
    unittest.main()
