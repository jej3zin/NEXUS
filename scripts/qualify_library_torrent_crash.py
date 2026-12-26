#!/usr/bin/env python3
"""R7b: actual controller death and native fixture recovery under a subreaper.

Only a dedicated supervisor's own child is intentionally killed. No production
data or public network. Fixture volume substitution is explicit.
"""
import argparse
from contextlib import contextmanager, ExitStack
import ctypes
import hashlib
import os
from pathlib import Path
import resource
import select
import shutil
import signal
import sqlite3
import struct
import tempfile
import time
import traceback

import qualify_library_torrent_isolation as isolation
from qualify_library_torrent_job import physical_volume, fixture_volume, FIXTURE, REQUEST
from qualify_library_torrent_relay import check_namespace
from qualify_library_torrent_resume import ResumeSource, FIRST, MISSING, PIECE_SIZE
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_handoff as handoff
from nexus import library_acquisition_native_job as native
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_storage as storage
from nexus.library_acquisition_state import State, Event
from nexus.library_quarantine_store import initialize
from nexus.library_quarantine_stage import initialize_objects
from nexus.library_quarantine_worker import worker_lease, WorkerBusy

EXPECTED=len(FIRST)*PIECE_SIZE
CONTENDER='c'*32
PR_SET_PDEATHSIG=1
PR_SET_CHILD_SUBREAPER=36
PR_GET_CHILD_SUBREAPER=37
BARRIER=struct.Struct("!II")


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def prctl(option, value=0):
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.prctl(option,value,0,0,0)!=0:
        err=ctypes.get_errno()
        raise OSError(err,os.strerror(err))


def direct_children():
    # Dedicated, single-threaded supervisor, never scan or signal other
    # users' processes. Unreaped direct children retain their PID identity.
    p=Path(f"/proc/self/task/{os.getpid()}/children")
    try:
        return tuple(int(v) for v in p.read_text().split())
    except FileNotFoundError:
        # Some restricted procfs configurations omit CONFIG_CHECKPOINT_RESTORE
        # children. Only the exact pidfd-tracked processes can be signalled;
        # wait4 must still establish ECHILD, never infer it from procfs.
        return ()


def has_children():
    try:
        os.waitid(os.P_ALL,0,os.WEXITED|os.WNOHANG|os.WNOWAIT)
    except ChildProcessError:
        return False
    return True


def reap_all(timeout, *, cleanup=False):
    """Wait until no children remain; cleanup on failure is a distinct path."""
    deadline=time.monotonic()+timeout
    statuses={}
    while True:
        try:
            pid,status,_=os.wait4(-1,os.WNOHANG)
        except ChildProcessError:
            return statuses
        if pid:
            statuses[pid]=status
            if time.monotonic()>=deadline:
                raise TimeoutError("Fixture descendant reaping exceeded deadline")
            continue
        if cleanup:
            for child in direct_children():
                try:
                    os.kill(child,signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if time.monotonic()>=deadline:
            raise TimeoutError("Supervisor still has live fixture descendants")
        time.sleep(.02)


def confirm_resume_exit(timeout=5):
    """Success requires ECHILD without cleanup, not an empty reaped-status map.

    The main sandbox command and its validated report have already succeeded.
    An adopted helper can exit during namespace teardown (including by signal).
    Its terminal status is diagnostic; it is not a live process. Never use
    cleanup kills to establish this success condition.
    """
    statuses=reap_all(timeout)
    require(not has_children(),"Residual fixture descendants after normal resume")
    require(all(os.WIFEXITED(status) or os.WIFSIGNALED(status)
                for status in statuses.values()),"Nonterminal descendant status")
    codes=[os.waitstatus_to_exitcode(status) for status in statuses.values()]
    print(f"PASS: normal resume descendants reaped={len(codes)}; "
          f"exit_codes={codes}; no remaining descendants",flush=True)
    if any(code!=0 for code in codes):
        print("NOTE: adopted helper terminal statuses include nonzero exits/signals; "
              "main sandbox command succeeded; no helper health assertion",flush=True)
    return codes


@contextmanager
def subreaper():
    require(not has_children(),"Dedicated supervisor must start without children")
    previous=ctypes.c_int()
    prctl(PR_GET_CHILD_SUBREAPER,ctypes.byref(previous))
    prctl(PR_SET_CHILD_SUBREAPER,1)
    try:
        actual=ctypes.c_int()
        prctl(PR_GET_CHILD_SUBREAPER,ctypes.byref(actual))
        require(actual.value==1,"Child subreaper not enabled")
        yield
        require(not has_children(),"Unexpected fixture descendants at supervisor exit")
    except BaseException:
        # Cleanup is allowed only for this supervisor's own direct children.
        # A failed no-residue check remains a failure even if cleanup succeeds.
        reap_all(5,cleanup=True)
        raise
    finally:
        prctl(PR_SET_CHILD_SUBREAPER,previous.value)


def read_barrier(fd, timeout):
    deadline=time.monotonic()+timeout
    data=bytearray()
    while len(data)<BARRIER.size:
        remaining=deadline-time.monotonic()
        if remaining<=0 or not select.select([fd],[],[],remaining)[0]:
            raise TimeoutError("Controller did not reach native crash barrier")
        chunk=os.read(fd,BARRIER.size-len(data))
        if not chunk:
            raise RuntimeError("Controller exited before native crash barrier")
        data.extend(chunk)
    return BARRIER.unpack(data)


def crash_controller(controller, *, ready_timeout=40, exit_timeout=5):
    """Caller is the dedicated subreaper; no fallback when pidfds unavailable."""
    require(not has_children(),"Crash supervisor already owns children")
    require(hasattr(os,"pidfd_open") and hasattr(signal,"pidfd_send_signal"),
            "Linux pidfd support required")
    probe=os.pidfd_open(os.getpid())
    try:
        signal.pidfd_send_signal(probe,0)
    finally:
        os.close(probe)
    supervisor=os.getpid()
    read_fd,write_fd=os.pipe2(os.O_CLOEXEC)
    try:
        pid=os.fork()
    except BaseException:
        os.close(read_fd)
        os.close(write_fd)
        raise
    if pid==0:
        os.close(read_fd)
        try:
            prctl(PR_SET_PDEATHSIG,signal.SIGKILL)
            require(os.getppid()==supervisor,"Supervisor disappeared")
            controller(write_fd)
        except BaseException:
            traceback.print_exc()
            os._exit(78)
        os._exit(79)
    os.close(write_fd)
    native_fd=controller_fd=None
    success=False
    start=time.monotonic()
    try:
        controller_fd=os.pidfd_open(pid)
        native_pid,size=read_barrier(read_fd,ready_timeout)
        require(native_pid not in (0,1,pid,supervisor) and size==EXPECTED,
                "Invalid native crash barrier")
        native_fd=os.pidfd_open(native_pid)
        require(not select.select([native_fd],[],[],0)[0],"Native launch already exited")
        # Barrier emitted by trusted controller after verified checkpoint and
        # an outstanding native request. Kill controller, not native worker.
        killed=time.monotonic()
        signal.pidfd_send_signal(controller_fd,signal.SIGKILL)
        statuses=reap_all(exit_timeout)
        require(pid in statuses and os.WIFSIGNALED(statuses[pid])
                and os.WTERMSIG(statuses[pid])==signal.SIGKILL,
                "Controller did not die from SIGKILL")
        require(bool(select.select([native_fd],[],[],0)[0]),
                "Exact captured native process is still alive")
        require(not has_children(),"Residual fixture descendants")
        print(f"PASS: controller SIGKILL; native pidfd exited; no remaining descendants "
              f"({time.monotonic()-killed:.3f}s)",flush=True)
        success=True
        return time.monotonic()-start
    finally:
        os.close(read_fd)
        try:
            # On a failed barrier/death check, cleanup only our descendants;
            # never retry or report such a test as successful.
            if not success:
                if controller_fd is None:
                    # Immediately after our fork, before any wait/reap, this
                    # exact direct child's PID cannot be reused.
                    try:
                        os.kill(pid,signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                for fd in (controller_fd,native_fd):
                    if fd is not None:
                        try:
                            signal.pidfd_send_signal(fd,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                reap_all(5,cleanup=True)
        finally:
            for fd in (controller_fd,native_fd):
                if fd is not None:
                    os.close(fd)


@contextmanager
def job_connections(root):
    with ExitStack() as stack:
        db=stack.enter_context(contextmanager_connection(root/"jobs/jobs.sqlite"))
        qdb=stack.enter_context(contextmanager_connection(root/"qdb/quarantine.sqlite"))
        df=os.open(root/"jobs",os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
        stack.callback(os.close,df)
        qf=os.open(root/"quarantine",os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
        stack.callback(os.close,qf)
        guardian=RuntimeGuardian(root/"guardian.sqlite",Policy(allowed=frozenset({
            gates.ENQUEUE,gates.RECOVER,gates.CONTROL,*native.ACTIONS})))
        yield guardian,db,qdb,df,qf


@contextmanager
def contextmanager_connection(path):
    db=sqlite3.connect(path,timeout=.15)
    try:
        yield db
    finally:
        db.close()


def qualify(root,uuid,mountpoint,*,contention=False,active_check=None):
    for name in ("jobs","partial","qdb","quarantine"):
        (root/name).mkdir(mode=0o700)
    with job_connections(root) as (guardian,db,qdb,df,qf):
        queue.initialize(db)
        initialize(qdb)
        initialize_objects(qdb)
        handoff.initialize_links(qdb)
        gates.guarded_enqueue(guardian,db,REQUEST,queue.Protocol.BITTORRENT,
            FIXTURE.source_digest,FIXTURE.policy_digest,FIXTURE.max_bytes,cancelled=lambda:False)
        if contention:
            gates.guarded_enqueue(guardian,db,CONTENDER,queue.Protocol.BITTORRENT,
                FIXTURE.source_digest,FIXTURE.policy_digest,FIXTURE.max_bytes,cancelled=lambda:False)

    def challenge_contention():
        # Separate connection and independently opened directory descriptor.
        # No second transfer process is created, even if admission regresses.
        def forbidden(*args):
            raise AssertionError("Concurrent native worker was launched")
        with job_connections(root) as (guardian,db,qdb,df,qf):
            try:
                native.guarded_native_job(guardian,db,df,qdb,qf,CONTENDER,0,
                    fixture=FIXTURE,run_worker=forbidden,uuid=uuid,mountpoint=mountpoint,
                    relative_dir=str((root/"partial").relative_to(mountpoint)),
                    reserve_bytes=0,cancelled=lambda:False,timeout_seconds=10)
            except WorkerBusy:
                pass
            else:
                raise RuntimeError("Concurrent native admission accepted")
            check_contender(db,qdb,expected_items=0)
        print("PASS: busy native queue denied second job before START or worker launch",flush=True)

    def check_contender(db,qdb,*,expected_items):
        candidate=queue._get(db,CONTENDER)
        require((candidate.state,candidate.revision)==(State.QUEUED,0)
                and storage._read_checkpoint(db,CONTENDER) is None
                and db.execute("SELECT count(*) FROM acquisition_history WHERE request_id=?",
                               (CONTENDER,)).fetchone()==(0,)
                and db.execute("SELECT count(*) FROM acquisition_handoffs WHERE request_id=?",
                               (CONTENDER,)).fetchone()==(0,)
                and not (root/"partial"/(CONTENDER+".partial")).exists()
                and qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()==(expected_items,),
                "Concurrent job mutated despite admission denial")

    def run(connections,revision,worker):
        guardian,db,qdb,df,qf=connections
        return native.guarded_native_job(guardian,db,df,qdb,qf,REQUEST,revision,
            fixture=FIXTURE,run_worker=worker,uuid=uuid,mountpoint=mountpoint,
            relative_dir=str((root/"partial").relative_to(mountpoint)),
            reserve_bytes=0,cancelled=lambda:False,timeout_seconds=90)

    def native_worker(folder,source,relay,stop,prefix,progress,on_process=None):
        folder.mkdir(mode=0o700)
        def serve(sock,info,requested):
            source.serve(sock,info,time.monotonic()+30)
            requested.update(source.ledger.ranges)
        with isolation.Decoys(folder) as decoys:
            report,data=isolation.exercise_worker(folder,decoys,bound_relay=relay,
                cancelled=stop,return_data=True,source_runner=serve,prefix=prefix,
                progress=lambda:progress(decoys),on_process=on_process)
            require(report["rechecked_pieces"]==len(prefix)//PIECE_SIZE,"Unexpected disk recheck")
            return data

    def controller(barrier_fd):
        with job_connections(root) as connections:
            source=ResumeSource(interrupt=True)
            process=None
            def started(value):
                nonlocal process
                process=value
            def worker(relay,stop,prefix,checkpoint):
                require(prefix==b"","Unexpected initial prefix")
                def progress(decoys):
                    saved=checkpoint()
                    if saved==EXPECTED and source.stalled.is_set():
                        require(source.ledger.verify()==EXPECTED and not source.eof.is_set(),
                                "Incomplete native source barrier")
                        decoys.assert_quiet()
                        require(process is not None and process.poll() is None and not stop(),
                                "Native engine no longer active")
                        if active_check is not None:
                            active_check(process.pid)
                        if contention:
                            challenge_contention()
                            require(process.poll() is None and not stop() and not source.eof.is_set(),
                                    "Active native worker terminated during contention challenge")
                        require(os.write(barrier_fd,BARRIER.pack(process.pid,saved))==BARRIER.size,
                                "Incomplete crash barrier")
                        while True:
                            signal.pause()
                return native_worker(root/"crash",source,relay,stop,prefix,progress,started)
            run(connections,0,worker)
            raise RuntimeError("Crash controller returned unexpectedly")

    cp_path=root/"partial"/(REQUEST+".partial")
    crash_time=crash_controller(controller)
    with job_connections(root) as connections:
        guardian,db,qdb,df,qf=connections
        require(db.execute("PRAGMA quick_check").fetchone()==("ok",)
                and qdb.execute("PRAGMA quick_check").fetchone()==("ok",),
                "DB integrity failure after SIGKILL")
        cp=storage._read_checkpoint(db,REQUEST)
        item=queue._get(db,REQUEST)
        require(cp is not None and cp.size==EXPECTED
                and cp.sha256==hashlib.sha256(isolation.DATA[:EXPECTED]).hexdigest()
                and cp_path.read_bytes()==isolation.DATA[:EXPECTED],"Invalid retained prefix")
        require((item.state,item.revision)==(State.TRANSFERRING,1)
                and qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()==(0,),
                "Unexpected crash publication")
        with worker_lease(df),worker_lease(qf):
            pass
        print(f"PASS: reopened databases; {EXPECTED} verified bytes; no receipt; leases free",flush=True)
        gates.guarded_recover(guardian,db,df,REQUEST,1,cancelled=lambda:False)
        gates.guarded_control(guardian,db,REQUEST,2,Event.REQUEUE,cancelled=lambda:False)
        resumed=ResumeSource(interrupt=False)
        def restart(relay,stop,prefix,checkpoint):
            require(prefix==isolation.DATA[:EXPECTED],"Resume prefix differs")
            data=native_worker(root/"resume",resumed,relay,stop,prefix,lambda _:None)
            require(resumed.ledger.verify()==len(MISSING)*PIECE_SIZE==len(isolation.DATA)-EXPECTED,
                    "Retransmitted or incomplete payload")
            # Before returning the complete output to the job coordinator:
            # no live sandbox descendants may survive to checkpoint/handoff.
            confirm_resume_exit()
            require(not stop(),"Native resume stopped during exit verification")
            return data
        begin=time.monotonic()
        receipt=run(connections,3,restart)
        resume_time=time.monotonic()-begin
        missing=resumed.ledger.verify()
        require(missing==len(MISSING)*PIECE_SIZE==len(isolation.DATA)-EXPECTED,
                "Retransmitted or incomplete payload")
        row=qdb.execute("""SELECT i.state,o.object_name FROM quarantine_items i
            JOIN quarantine_objects o ON o.item_id=i.id WHERE i.id=?""",(receipt.item_id,)).fetchone()
        require(receipt.sha256==isolation.DIGEST and receipt.size==len(isolation.DATA)
                and receipt.revision==6 and queue._get(db,REQUEST).state is State.QUARANTINED
                and row is not None and row[0]=="pending"
                and qdb.execute("SELECT count(*) FROM quarantine_items").fetchone()==(1,)
                and cp_path.read_bytes()==isolation.DATA
                and (root/"quarantine"/row[1]).read_bytes()==isolation.DATA,
                "Incorrect final quarantine receipt")
        if contention:
            check_contender(db,qdb,expected_items=1)
        require(all(guardian.audit(action=a,decision="allow") for a in
                    (*native.ACTIONS,gates.RECOVER,gates.CONTROL)),"Missing Guardian audit")
        with worker_lease(df),worker_lease(qf):
            pass
    require(not has_children(),"Unexpected fixture descendants after quarantine handoff")
    print(f"PASS: fresh native recheck; only {missing} missing bytes; one pending quarantine item",flush=True)
    print("SHA-256:",receipt.sha256)
    print(f"Fixture wall time: crash phase {crash_time:.3f}s; resume {resume_time:.3f}s",flush=True)
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--data-dir",help="Approved writable separate ext4 directory")
    group.add_argument("--fixture-filesystem",action="store_true")
    args=parser.parse_args()
    check_namespace()
    if args.fixture_filesystem:
        parent=None
    else:
        parent,uuid,mountpoint=physical_volume(args.data_dir)
    root=Path(tempfile.mkdtemp(prefix="nexus-r7b-",dir=parent))
    before_self=resource.getrusage(resource.RUSAGE_SELF)
    before_children=resource.getrusage(resource.RUSAGE_CHILDREN)
    start=time.monotonic()
    try:
        with subreaper():
            if args.fixture_filesystem:
                with fixture_volume(root) as (uuid,mountpoint):
                    qualify(root,uuid,mountpoint)
            else:
                qualify(root,uuid,mountpoint)
    except BaseException:
        print("R7b FAILED; private synthetic evidence retained:",root,flush=True)
        raise
    own=resource.getrusage(resource.RUSAGE_SELF)
    children=resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu=(own.ru_utime+own.ru_stime-before_self.ru_utime-before_self.ru_stime+
         children.ru_utime+children.ru_stime-before_children.ru_utime-before_children.ru_stime)
    print(f"Observed wall={time.monotonic()-start:.3f}s CPU={cpu:.3f}s "
          f"supervisor_peak_RSS={own.ru_maxrss}KiB largest_reaped_child_peak_RSS={children.ru_maxrss}KiB")
    print("NOTE: RSS is not simultaneous group memory; no production cgroup or throughput qualification")
    shutil.rmtree(root)
    if args.fixture_filesystem:
        print("NOTE: volume discovery substituted; physical ext4 not qualified")
        print("=== R7b NATIVE CRASH FIXTURE PASS ===")
    else:
        print("=== R7b NATIVE CRASH PHYSICAL EXT4 PASS ===")


if __name__=="__main__":
    main()
