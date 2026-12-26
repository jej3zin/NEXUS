"""Real Linux supervisor/child/SQLite tests; synthetic protocol worker only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[3]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import qualify_library_torrent_crash as crash
import qualify_library_torrent_isolation as isolation
from test_library_torrent_isolation_fixture import report,spec
sys.path.remove(str(SCRIPTS))

# Separate executable process serving the native side of the same real
# anonymous relay. This deliberately models parent death; it is not bwrap.
ENGINE=r"""
import ctypes,os,signal,socket,struct,sys
from pathlib import Path
parent=os.getppid()
if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=parent:
    raise RuntimeError("Parent-death protection failed")
h=bytes.fromhex(sys.argv[1])
s=socket.socket(fileno=0)
s.settimeout(10)
def exact(n):
    data=bytearray()
    while len(data)<n:
        p=s.recv(n-len(data))
        if not p: raise EOFError()
        data.extend(p)
    return bytes(data)
s.sendall(b'\x13BitTorrent protocol'+bytes(8)+h+bytes(20))
exact(68); exact(6)
s.sendall(struct.pack('>IB',1,2))
assert exact(5)==struct.pack('>IB',1,1)
first=int(sys.argv[4])
path=Path(sys.argv[2],'fixture.bin')
data=bytearray(path.read_bytes()[:first*16384] if first else b"")
for i in range(first,4):
    s.sendall(struct.pack('>IBIII',13,6,i,0,16384))
    assert exact(13)==struct.pack('>IBII',16393,7,i,0)
    data.extend(exact(16384))
path.write_bytes(data)
s.shutdown(socket.SHUT_WR)
assert not s.recv(1)
s.close()
print(sys.argv[3])
"""


def synthetic_integrated():
    class Decoys:
        def __init__(self,root):
            pass
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
        def spec(self):
            return spec()
        def assert_quiet(self):
            pass

    def command(destination,s):
        first=s["resume_size"]//16384
        value=report(s)
        value["rechecked_pieces"]=first
        return [sys.executable,"-c",ENGINE,isolation.MANIFEST.info_hash.hex(),
                str(destination),json.dumps(value),str(first)]

    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        with crash.subreaper(), crash.fixture_volume(root) as (uuid,mountpoint), \
             patch.object(isolation,"Decoys",Decoys), \
             patch.object(isolation,"build_command",side_effect=command):
            crash.qualify(root,uuid,mountpoint)


def negative_control():
    # A peer subprocess that deliberately lacks parent-death linkage. The
    # supervisor must fail on the residual and clean its own child, not PASS.
    def controller(fd):
        worker=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"],
                                 close_fds=True)
        os.write(fd,crash.BARRIER.pack(worker.pid,crash.EXPECTED))
        while True:
            import signal
            signal.pause()
    with crash.subreaper():
        try:
            crash.crash_controller(controller,ready_timeout=5,exit_timeout=.4)
        except TimeoutError:
            if crash.has_children():
                raise AssertionError("Negative control cleanup failed")
            print("NEGATIVE CONTROL PASS")
        else:
            raise AssertionError("Leaked subprocess was accepted")


def premature_exit():
    def controller(fd):
        return
    with crash.subreaper():
        try:
            crash.crash_controller(controller,ready_timeout=5)
        except RuntimeError:
            if crash.has_children():
                raise AssertionError("Premature child not cleaned")
            print("PREMATURE EXIT PASS")
        else:
            raise AssertionError("Missing native barrier accepted")


@unittest.skipUnless(sys.platform=="linux" and hasattr(os,"pidfd_open"),"Linux pidfd fixture")
class CrashQualificationTests(unittest.TestCase):
    def run_isolated(self,name,expected):
        # The subreaper owns only this dedicated subprocess's fixture children;
        # never run the destructive fault injection in the pytest process.
        result=subprocess.run([sys.executable,"-c",
            f"import sys; sys.path.insert(0,{str(Path(__file__).parent)!r}); "
            f"import test_library_torrent_crash_fixture as t; t.{name}()"],
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=45)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn(expected,result.stdout)
        return result.stdout

    def test_integrated_crash_and_resume_with_real_synthetic_child(self):
        output=self.run_isolated("synthetic_integrated","only 32768 missing bytes")
        self.assertIn("native pidfd exited; no remaining descendants",output)
        self.assertIn("32768 verified bytes; no receipt; leases free",output)
        self.assertIn(isolation.DIGEST,output)

    def test_surviving_child_fails_and_is_cleaned(self):
        output=self.run_isolated("negative_control","NEGATIVE CONTROL PASS")
        self.assertNotIn("native pidfd exited",output)

    def test_premature_controller_exit_never_passes(self):
        self.run_isolated("premature_exit","PREMATURE EXIT PASS")


if __name__=="__main__":
    unittest.main()
