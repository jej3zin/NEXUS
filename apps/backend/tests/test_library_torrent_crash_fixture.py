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
import qualify_library_native_scan as native_scan
import qualify_library_torrent_isolation as isolation
from test_library_torrent_isolation_fixture import report,spec
sys.path.remove(str(SCRIPTS))

# Separate executable process serving the native side of the same real
# anonymous relay. This deliberately models parent death; it is not bwrap.
ENGINE=r"""
import ctypes,os,signal,socket,struct,sys,time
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
# A namespace helper can outlive the main worker's successful return. It
# inherits no open relay/reporting descriptor and is adopted by the supervisor.
if first and sys.argv[5]!="none":
    if os.fork()==0:
        for fd in (0,1,2):
            try: os.close(fd)
            except OSError: pass
        mode=sys.argv[5]
        time.sleep(2.0 if mode=="slow" else .15)
        if mode=="signaled": os.kill(os.getpid(),signal.SIGTERM)
        os._exit(0)
print(sys.argv[3])
"""


def synthetic_integrated(helper="none",*,contention=False,scan_after=False,tamper=False):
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
                str(destination),json.dumps(value),str(first),helper]

    with tempfile.TemporaryDirectory(prefix="nexus-r7e-" if scan_after else "nexus-crash-") as tmp:
        root=Path(tmp)
        original=crash.confirm_resume_exit
        try:
            with crash.subreaper(), crash.fixture_volume(root) as (uuid,mountpoint), \
                 patch.object(isolation,"Decoys",Decoys), \
                 patch.object(isolation,"build_command",side_effect=command), \
                 patch.object(crash,"confirm_resume_exit",side_effect=(
                     lambda:original(.15 if helper=="slow" else 5))):
                receipt=crash.qualify(root,uuid,mountpoint,contention=contention or scan_after)
        except TimeoutError as exc:
            if helper!="slow" or "live fixture descendants" not in str(exc):
                raise
            # The main synthetic engine completed, but its live descendant
            # blocked publication. Explicitly check the durable prefix and the
            # quarantine database after the failed gate and failure cleanup.
            with crash.job_connections(root) as (_,db,qdb,df,qf):
                cp=crash.storage._read_checkpoint(db,crash.REQUEST)
                job=crash.queue._get(db,crash.REQUEST)
                if (cp is None or cp.size!=crash.EXPECTED
                        or (root/"partial"/(crash.REQUEST+".partial")).read_bytes()!=isolation.DATA[:crash.EXPECTED]
                        or (job.state,job.revision)!=(crash.State.TRANSFERRING,4)
                        or qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()!=(0,)):
                    raise AssertionError("Live descendant permitted publication")
                with crash.worker_lease(df),crash.worker_lease(qf):
                    pass
            if crash.has_children():
                raise AssertionError("Failed resume cleanup left a child")
            print("LIVE RESUME HELPER BLOCKED BEFORE PUBLICATION")
        else:
            if helper=="slow":
                raise AssertionError("Live resume helper was accepted")
            if scan_after:
                from nexus.library_scanner_contract import Evidence,Verdict
                from dataclasses import replace
                calls=[]
                def scanner(fd,*,sha256: str,size,policy_id,cancelled):
                    data=os.pread(fd,size,0)
                    assert data==isolation.DATA and sha256==isolation.DIGEST
                    calls.append(data)
                    return Evidence(Verdict.SUSPICIOUS,sha256,size,"fixture","fixture",
                                    "cvd:fixture:sha256:"+sha256,policy_id)
                native_scan.write_receipt(root,replace(receipt,item_id="0"*32) if tamper else receipt)
                with patch.object(native_scan,"idle"),patch(
                        "nexus.library_scanner_executor.execute_signature_candidate",scanner):
                    try:
                        native_scan.qualify(root,identity=native_scan.root_identity(root),
                                            uuid=uuid,mountpoint=mountpoint)
                    except RuntimeError as exc:
                        if not tamper or calls or "pending stored object" not in str(exc):
                            raise
                        print("FORGED NATIVE RECEIPT REFUSED BEFORE SCAN")
                    else:
                        assert not tamper and len(calls)==1
                        print("EXACT NATIVE RECEIPT SCANNED AFTER CHILD CLEANUP")


def synthetic_scan():
    synthetic_integrated(scan_after=True)


def synthetic_bad_receipt():
    synthetic_integrated(scan_after=True,tamper=True)


def synthetic_contention():
    synthetic_integrated(contention=True)


def synthetic_reaped_helper():
    synthetic_integrated("exited")


def synthetic_signaled_helper():
    synthetic_integrated("signaled")


def synthetic_live_helper():
    synthetic_integrated("slow")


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

    def test_contention_inside_live_checkpoint_keeps_second_job_queued(self):
        output=self.run_isolated("synthetic_contention","busy native queue denied second job")
        self.assertIn("one pending quarantine item",output)
        self.assertLess(output.index("busy native queue denied"),output.index("controller SIGKILL"))

    def test_recovered_native_receipt_scanned_after_child_cleanup(self):
        output=self.run_isolated("synthetic_scan","EXACT NATIVE RECEIPT SCANNED AFTER CHILD CLEANUP")
        self.assertIn("review audited, release blocked, contender unchanged",output)
        self.assertLess(output.index("no remaining descendants"),output.index("exact native receipt from recovered job scanned"))

    def test_forged_native_receipt_refused_before_scan(self):
        output=self.run_isolated("synthetic_bad_receipt","FORGED NATIVE RECEIPT REFUSED BEFORE SCAN")
        self.assertNotIn("exact native receipt from recovered job scanned",output)

    def test_adopted_exited_helper_is_reaped_before_quarantine(self):
        output=self.run_isolated("synthetic_reaped_helper","only 32768 missing bytes")
        self.assertIn("descendants reaped=1; exit_codes=[0]; no remaining descendants",output)
        self.assertLess(output.index("descendants reaped=1"),output.index("one pending quarantine item"))

    def test_terminal_signaled_helper_reported_not_mistaken_for_live(self):
        output=self.run_isolated("synthetic_signaled_helper","only 32768 missing bytes")
        self.assertIn("descendants reaped=1; exit_codes=[-15]; no remaining descendants",output)
        self.assertIn("no helper health assertion",output)

    def test_live_adopted_helper_blocks_resume_and_quarantine(self):
        output=self.run_isolated("synthetic_live_helper","LIVE RESUME HELPER BLOCKED BEFORE PUBLICATION")
        self.assertNotIn("one pending quarantine item",output)

    def test_surviving_child_fails_and_is_cleaned(self):
        output=self.run_isolated("negative_control","NEGATIVE CONTROL PASS")
        self.assertNotIn("native pidfd exited",output)

    def test_premature_controller_exit_never_passes(self):
        self.run_isolated("premature_exit","PREMATURE EXIT PASS")


if __name__=="__main__":
    unittest.main()
