#!/usr/bin/env python3
"""R7d: bound the native crash/resume fixture in a user systemd service.

Run as the regular host user. No production service modification, external
network, stress/OOM test or new permission. The existing rootless fixture
still creates independent outer and inner network namespaces.
"""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import qualify_library_torrent_crash as crash
import qualify_library_native_scan as native_scan
from qualify_library_torrent_job import fixture_volume, physical_volume
from qualify_library_torrent_relay import check_namespace

UNIT="nexus-acquisition-resource-qualification.service"
MEMORY=768*1024**2
TASKS=64
CPU_PERCENT=50
RUNTIME=120
CGROOT=Path("/sys/fs/cgroup")
SYSTEMCTL="/usr/bin/systemctl"
PYTHON="/usr/bin/python"
PROPERTIES=(
    f"MemoryMax={MEMORY}", "MemorySwapMax=0",
    f"CPUQuota={CPU_PERCENT}%", "CPUQuotaPeriodSec=100ms", f"TasksMax={TASKS}",
    f"RuntimeMaxSec={RUNTIME}", "TimeoutStopSec=5", "KillMode=control-group",
    "NoNewPrivileges=yes", "UMask=0077", "Delegate=no",
    "MemoryAccounting=yes", "TasksAccounting=yes",
)
MANAGER={
    "MemoryMax":str(MEMORY), "MemorySwapMax":"0", "TasksMax":str(TASKS),
    "CPUQuotaPerSecUSec":"500ms", "RuntimeMaxUSec":"2min",
    "TimeoutStopUSec":"5s", "KillMode":"control-group", "NoNewPrivileges":"yes",
    "Delegate":"no",
}
SCRIPT=str(Path(__file__).resolve())


def require(condition,message):
    if not condition:
        raise RuntimeError(message)


def fields(text,sep):
    result={}
    for line in text.splitlines():
        pair=line.split(sep,1) if sep else line.split()
        require(len(pair)==2 and pair[0] and pair[1] and pair[0] not in result,
                "Malformed or duplicate resource field")
        result[pair[0]]=pair[1]
    return result


def expected_path(uid):
    return f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{UNIT}"


def unified_path(text,uid):
    lines=text.splitlines()
    prefix=expected_path(uid)
    require(lines==["0::"+prefix],"Expected exact dedicated user cgroup v2 service")
    return prefix


def manager_binding(record,*,uid,pid,invocation,cgroup):
    require(re.fullmatch(r"[0-9a-f]{32}",invocation or "") is not None
            and record.get("InvocationID")==invocation
            and record.get("MainPID")==str(pid)
            and record.get("ControlGroup")==unified_path("0::"+cgroup,uid)
            and record.get("ActiveState")=="active",
            "Unexpected systemd unit identity")
    require(all(record.get(k)==v for k,v in MANAGER.items()),
            "Systemd resource policy mismatch")


def number(text):
    require(re.fullmatch(r"0|[1-9][0-9]*",text) is not None,
            "Invalid or unlimited resource counter")
    return int(text)


def counters(path):
    return {k:number(v) for k,v in fields(path.read_text(),None).items()}


@dataclass(frozen=True)
class Sample:
    memory_current:int
    memory_peak:int
    swap_current:int
    tasks_current:int
    tasks_peak:int
    cpu_usage_usec:int
    cpu_throttled_usec:int
    cpu_throttled_periods:int


def snapshot(path):
    """Read kernel-enforced local group controls; never write to cgroupfs."""
    def read(name):
        return (path/name).read_text().strip()

    require(read("cgroup.type")=="domain" and
            read("memory.max")==str(MEMORY) and read("memory.swap.max")=="0" and
            read("pids.max")==str(TASKS) and read("cpu.max")=="50000 100000" and
            read("cpu.max.burst")=="0",
            "Kernel resource control mismatch")
    memory=counters(path/"memory.events")
    pids=counters(path/"pids.events")
    cpu=counters(path/"cpu.stat")
    require(all(memory.get(k)==0 for k in ("max","oom","oom_kill")) and
            memory.get("oom_group_kill",0)==0 and pids.get("max")==0,
            "Resource ceiling or OOM event observed")
    mc=number(read("memory.current"))
    mp=number(read("memory.peak"))
    sc=number(read("memory.swap.current"))
    tc=number(read("pids.current"))
    tp=number(read("pids.peak"))
    require(0<mc<=MEMORY and mc<=mp<=MEMORY and sc==0 and
            0<tc<=tp<=TASKS,"Resource measurement exceeded policy")
    return Sample(mc,mp,sc,tc,tp,cpu["usage_usec"],cpu["throttled_usec"],cpu["nr_throttled"])


def active_members(path,supervisor,controller,worker):
    members={number(pid) for pid in (path/"cgroup.procs").read_text().split()}
    require(len({supervisor,controller,worker})==3 and
            {supervisor,controller,worker}<=members and
            not any(p.is_dir() for p in path.iterdir()),
            "Active controller or native launch outside resource group")
    snapshot(path)


def singleton(path,pid):
    require((path/"cgroup.procs").read_text().split()==[str(pid)]
            and not any(p.is_dir() for p in path.iterdir()),
            "Unexpected live processes or nested cgroups")


def delta(before,after):
    usage=after.cpu_usage_usec-before.cpu_usage_usec
    throttled=after.cpu_throttled_usec-before.cpu_throttled_usec
    periods=after.cpu_throttled_periods-before.cpu_throttled_periods
    require(usage>0 and throttled>=0 and periods>=0 and
            before.memory_peak<=after.memory_peak and before.tasks_peak<=after.tasks_peak,
            "Resource counters regressed or no CPU usage observed")
    return {"job_cpu_usec":usage,"throttled_usec":throttled,"throttled_periods":periods,
            "group_memory_peak_bytes":after.memory_peak,"group_tasks_peak":after.tasks_peak,
            "group_swap_current_bytes":after.swap_current}


def inside(args):
    check_namespace()
    cgroup=unified_path(Path("/proc/self/cgroup").read_text(),args.host_uid)
    require(cgroup==args.cgroup,"Cgroup changed across namespace entry")
    path=CGROOT/cgroup.lstrip("/")
    singleton(path,os.getpid())
    before=snapshot(path)
    if args.data_dir:
        parent,uuid,mountpoint=physical_volume(args.data_dir)
    else:
        parent=None
    if args.retained_root:
        root=Path(args.retained_root)
        native_scan.check_root(root,args.root_identity,empty=True,parent=parent)
    else:
        root=Path(tempfile.mkdtemp(prefix="nexus-r7d-",dir=parent))
    start=time.monotonic()
    supervisor=os.getpid()

    def active_check(worker):
        active_members(path,supervisor,os.getpid(),worker)
        print("PASS: active native launch, controller and supervisor share capped cgroup",flush=True)

    try:
        print("PASS: exact kernel caps: memory=768MiB swap=0 CPU=50% tasks=64",flush=True)
        with crash.subreaper():
            if args.data_dir:
                receipt=crash.qualify(root,uuid,mountpoint,contention=True,active_check=active_check)
            else:
                with fixture_volume(root) as (uuid,mountpoint):
                    receipt=crash.qualify(root,uuid,mountpoint,contention=True,active_check=active_check)
        require(unified_path(Path("/proc/self/cgroup").read_text(),args.host_uid)==cgroup,
                "Cgroup changed during qualification")
        singleton(path,os.getpid())
        metrics=delta(before,snapshot(path))
        metrics["wall_seconds"]=round(time.monotonic()-start,3)
        require(metrics["wall_seconds"]<RUNTIME,"Fixture runtime exceeded policy")
        print("GROUP RESOURCE METRICS:",json.dumps(metrics,sort_keys=True),flush=True)
        print("PASS: no ceiling/OOM events, no remaining group processes except supervisor",flush=True)
        if args.retained_root:
            native_scan.check_root(root,args.root_identity,parent=parent)
            native_scan.write_receipt(root,receipt)
            print("PASS: exact native receipt retained for host scanner",flush=True)
        else:
            shutil.rmtree(root)
    except BaseException:
        print("R7d FAILED; private synthetic evidence retained:",root,flush=True)
        raise
    if args.data_dir:
        print("=== R7d NATIVE RESOURCE PHYSICAL EXT4 PASS ===",flush=True)
    else:
        print("NOTE: volume discovery substituted; physical ext4 not qualified",flush=True)
        print("=== R7d NATIVE RESOURCE FIXTURE PASS ===",flush=True)


def storage_args(args):
    return ["--data-dir",args.data_dir] if args.data_dir else ["--fixture-filesystem"]


def retained_args(args):
    if args.retained_root:
        return ["--retained-root",args.retained_root,"--root-identity",args.root_identity]
    return []


def service(args):
    uid=os.getuid()
    require(uid!=0,"Regular host user required")
    cgroup=unified_path(Path("/proc/self/cgroup").read_text(),uid)
    env={**os.environ,"LC_ALL":"C","XDG_RUNTIME_DIR":f"/run/user/{uid}"}
    command=[SYSTEMCTL,"--user","show",UNIT]
    for key in (*MANAGER,"InvocationID","MainPID","ControlGroup","ActiveState"):
        command.extend(("-p",key))
    output=subprocess.check_output(command,text=True,timeout=10,env=env)
    manager_binding(fields(output,"="),uid=uid,pid=os.getpid(),
                    invocation=os.environ.get("INVOCATION_ID"),cgroup=cgroup)
    path=CGROOT/cgroup.lstrip("/")
    snapshot(path)
    singleton(path,os.getpid())
    print("PASS: exact systemd service identity, runtime and control-group cleanup policy",flush=True)
    env["NEXUS_HOST_NETNS"]=os.readlink("/proc/self/ns/net")
    argv=["/usr/bin/unshare","--user","--map-root-user","--net","/usr/bin/bash","-c",
          'set -Eeuo pipefail; /usr/bin/ip link set lo up; exec "$@"',"bash",
          PYTHON,SCRIPT,"--inside","--host-uid",str(uid),"--cgroup",cgroup,
          *storage_args(args),*retained_args(args)]
    os.execve(argv[0],argv,env)


def listed(env):
    output=subprocess.check_output([SYSTEMCTL,"--user","list-units","--all","--plain",
        "--no-legend",UNIT],text=True,timeout=5,env=env)
    return bool(output.strip())


def launch_service(args):
    uid=os.getuid()
    require(uid!=0,"Run without sudo")
    env={**os.environ,"LC_ALL":"C"}
    require(not listed(env),"An existing qualification service is present; no replacement")
    cmd=["/usr/bin/systemd-run","--user","--wait","--pipe","--collect",
         "--unit="+UNIT,"--slice=app.slice","--service-type=exec"]
    cmd.extend("-p"+p for p in PROPERTIES)
    cmd.extend((PYTHON,SCRIPT,"--service",*storage_args(args),*retained_args(args)))
    # The fixed unit name is atomic admission by the user manager for this
    # qualification profile. Never stop/replace a competing invocation.
    subprocess.run(cmd,check=True,timeout=RUNTIME+30,env=env)
    deadline=time.monotonic()+10
    path=CGROOT/expected_path(uid).lstrip("/")
    while listed(env) or path.exists():
        if time.monotonic()>=deadline:
            raise RuntimeError("Qualification unit/cgroup not collected or concurrently reused")
        time.sleep(.2)
    print("PASS: systemd qualification unit and cgroup collected",flush=True)
    print("=== R7d RESOURCE QUALIFICATION PASS ===",flush=True)


def launch(args):
    require(os.getuid()!=0,"Run without sudo")
    approved=physical_volume(args.data_dir) if args.data_dir else None
    if not args.scan_after:
        return launch_service(args)
    # New directory owned by this invocation only. Do not point this at an
    # existing acquisition store. The child retains it until verified host scan.
    root=Path(tempfile.mkdtemp(prefix="nexus-r7e-",dir=approved[0] if approved else None)).resolve()
    identity=native_scan.root_identity(root)
    args.retained_root=str(root)
    args.root_identity=identity

    def recheck():
        native_scan.check_root(root,identity,parent=approved[0] if approved else None)
        if approved:
            require(physical_volume(args.data_dir)==approved,"Physical volume identity changed")

    try:
        recheck()
        # Require scanner admission before starting acquisition; don't keep
        # its lease during the native phase (the scanner executor owns it).
        native_scan.idle()
        launch_service(args)
        recheck()
        if approved:
            _,uuid,mountpoint=approved
        else:
            uuid,mountpoint="synthetic-volume",str(root)
        # Service is collected, so run the actual ClamAV in the original host
        # namespace and normal uid. This invocation's native and scanner phases do not overlap.
        native_scan.qualify(root,identity=identity,uuid=uuid,mountpoint=mountpoint,recheck=recheck)
        recheck()
        shutil.rmtree(root)
    except BaseException:
        print("R7e FAILED; private synthetic evidence retained:",root,flush=True)
        raise
    if approved:
        print("=== R7e NATIVE SCAN PHYSICAL EXT4 PASS ===",flush=True)
    else:
        print("NOTE: volume discovery substituted; physical ext4 not qualified",flush=True)
        print("=== R7e NATIVE SCAN FIXTURE PASS ===",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    target=parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--data-dir")
    target.add_argument("--fixture-filesystem",action="store_true")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--service",action="store_true",help=argparse.SUPPRESS)
    mode.add_argument("--inside",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--scan-after",action="store_true",
                        help="R7e: scan the retained native fixture after unit collection")
    parser.add_argument("--retained-root",help=argparse.SUPPRESS)
    parser.add_argument("--root-identity",help=argparse.SUPPRESS)
    parser.add_argument("--host-uid",type=int,help=argparse.SUPPRESS)
    parser.add_argument("--cgroup",help=argparse.SUPPRESS)
    args=parser.parse_args()
    require(bool(args.retained_root)==bool(args.root_identity)
            and (not args.retained_root or args.service or args.inside)
            and (not args.scan_after or not(args.service or args.inside)),
            "Unexpected retained-root flags")
    if args.inside:
        require(args.host_uid is not None and args.host_uid>0 and args.cgroup,
                "Missing host cgroup binding")
        inside(args)
    else:
        require(args.host_uid is None and args.cgroup is None,"Unexpected internal flags")
        (service if args.service else launch)(args)


if __name__=="__main__":
    main()
