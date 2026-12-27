"""Dedicated semantic fixture controller crash barrier and passive cleanup.

Only the owned controller is deliberately killed. The native PID is captured
by the trusted controller at the exact sent-request marker. bwrap's existing
die-with-parent policy must terminate it without supervisor cleanup signals.
"""
import os
from pathlib import Path
import re
import select
import signal
import struct
from time import monotonic
import traceback

from qualify_library_torrent_crash import (
    PR_SET_PDEATHSIG, prctl, subreaper, reap_all, has_children)
import qualify_library_semantic_isolation as iso

FRAME=struct.Struct("!I64s64s")


def digest(value):
    iso.require(type(value) is str and re.fullmatch(r"[a-f0-9]{64}",value),
                "Invalid semantic crash digest")
    return value.encode("ascii")


def hold(fd,pid,attempt,request):
    data=FRAME.pack(pid,digest(attempt),digest(request))
    iso.require(os.write(fd,data)==len(data),"Incomplete crash marker")
    while True:
        signal.pause()


def read_marker(fd,timeout):
    deadline=monotonic()+timeout
    raw=bytearray()
    while len(raw)<FRAME.size:
        remaining=deadline-monotonic()
        if remaining<=0 or not select.select([fd],[],[],remaining)[0]:
            raise TimeoutError("Semantic controller crash marker timed out")
        part=os.read(fd,FRAME.size-len(raw))
        iso.require(bool(part),"Controller closed before crash marker")
        raw.extend(part)
    pid,attempt,request=FRAME.unpack(raw)
    a,r=attempt.decode("ascii"),request.decode("ascii")
    digest(a)
    digest(r)
    return pid,a,r


def check_group(group,controller,native):
    expected="0::"+iso.group_path(os.getuid())
    for pid in (os.getpid(),controller,native):
        iso.require(Path(f"/proc/{pid}/cgroup").read_text().splitlines()==[expected],
                    "Crash descendant outside dedicated cgroup")
    ids={int(x) for x in (group/"cgroup.procs").read_text().split()}
    iso.require({os.getpid(),controller,native}<=ids,"Missing live crash members")
    iso.snapshot(group)


def crash_controller(controller,group,expected_request,*,ready_timeout=40,exit_timeout=5):
    """Fork only inside the unique fixture service; no production PID inputs."""
    digest(expected_request)
    iso.require(hasattr(os,"pidfd_open") and hasattr(signal,"pidfd_send_signal"),
                "Linux pidfd support required")
    with subreaper():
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
                iso.require(os.getppid()==supervisor,"Crash supervisor disappeared")
                controller(write_fd)
            except BaseException:
                traceback.print_exc()
                os._exit(78)
            os._exit(79)
        os.close(write_fd)
        controller_fd=native_fd=None
        success=False
        try:
            controller_fd=os.pidfd_open(pid)
            native_pid,attempt,request=read_marker(read_fd,ready_timeout)
            iso.require(request==expected_request and native_pid not in (0,1,pid,supervisor),
                        "Unexpected exact crash request/child")
            # Validate direct parentage before opening the native pidfd.
            status=Path(f"/proc/{native_pid}/status").read_text().splitlines()
            iso.require([row.split()[1] for row in status if row.startswith("PPid:")]==[str(pid)],
                        "Crash marker does not identify controller child")
            native_fd=os.pidfd_open(native_pid)
            iso.require(not select.select([controller_fd,native_fd],[],[],0)[0],
                        "Crash challenge already exited")
            check_group(group,pid,native_pid)
            killed=monotonic()
            signal.pidfd_send_signal(controller_fd,signal.SIGKILL)
            statuses=reap_all(exit_timeout)
            iso.require(pid in statuses and os.WIFSIGNALED(statuses[pid])
                        and os.WTERMSIG(statuses[pid])==signal.SIGKILL,
                        "Controller SIGKILL not confirmed")
            iso.require(bool(select.select([native_fd],[],[],0)[0]) and not has_children(),
                        "Native child or adopted descendant did not exit")
            iso.wait_empty(group)
            iso.snapshot(group)
            elapsed=round(monotonic()-killed,3)
            success=True
            return dict(crashed_attempt_sha256=attempt,sent_request_sha256=request,
                        controller_sigkill=True,native_pidfd_exited=True,
                        descendants_collected=True,cleanup_seconds=elapsed)
        finally:
            os.close(read_fd)
            if not success:
                # Only the owned, never-reaped child and a validated native
                # pidfd are signalled on failure. Failure remains failure.
                if controller_fd is None:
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
            for fd in (controller_fd,native_fd):
                if fd is not None:
                    os.close(fd)
