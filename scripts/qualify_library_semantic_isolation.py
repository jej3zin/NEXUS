#!/usr/bin/env python3
"""R3d: fixed read-only artifact mount probe and synthetic STOP, no inference."""
import argparse
import json
import os
from pathlib import Path
import re
import resource
import select
import socket
import subprocess
import sys
import tempfile
import time

SCRIPT = Path(__file__).resolve()
PKG = SCRIPT.parents[1]/"apps/backend/nexus"
UNIT = "nexus-semantic-resource-qualification.service"
MEMORY = 2*1024**3
TASKS = 64
RUNTIME = 120
CGROOT = Path("/sys/fs/cgroup")
PROPERTIES = (f"MemoryMax={MEMORY}", "MemorySwapMax=0", "CPUQuota=100%",
              "CPUQuotaPeriodSec=100ms", f"TasksMax={TASKS}", f"RuntimeMaxSec={RUNTIME}",
              "TimeoutStopSec=5", "KillMode=control-group", "NoNewPrivileges=yes",
              "UMask=0077", "Delegate=no", "MemoryAccounting=yes", "TasksAccounting=yes")
MANAGER = {"MemoryMax": str(MEMORY), "MemorySwapMax": "0", "CPUQuotaPerSecUSec": "1s",
           "RuntimeMaxUSec": "2min", "TasksMax": str(TASKS), "TimeoutStopUSec": "5s",
           "KillMode": "control-group", "NoNewPrivileges": "yes", "Delegate": "no"}
READY = b"ARTIFACT_PROBE_READY\n"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def environment():
    uid = os.getuid()
    return {"PATH": "/usr/bin", "LC_ALL": "C", "XDG_RUNTIME_DIR": f"/run/user/{uid}",
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}


def group_path(uid):
    return f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{UNIT}"


def manager_check(record, *, pid, invocation, path):
    require(re.fullmatch(r"[a-f0-9]{32}", invocation or "") is not None
            and record.get("InvocationID") == invocation and record.get("MainPID") == str(pid)
            and record.get("ControlGroup") == path and record.get("ActiveState") == "active"
            and all(record.get(key) == value for key,value in MANAGER.items()),
            "Semantic qualification manager identity/policy mismatch")


def snapshot(path):
    from qualify_library_acquisition_resources import Sample, counters, number
    def read(name):
        return (path/name).read_text().strip()
    require(read("cgroup.type") == "domain" and read("memory.max") == str(MEMORY)
            and read("memory.swap.max") == "0" and read("pids.max") == str(TASKS)
            and read("cpu.max") == "100000 100000" and read("cpu.max.burst") == "0",
            "Semantic qualification kernel policy mismatch")
    mem, pids, cpu = (counters(path/name) for name in ("memory.events", "pids.events", "cpu.stat"))
    require(all(mem.get(key) == 0 for key in ("max", "oom", "oom_kill"))
            and mem.get("oom_group_kill", 0) == 0 and pids.get("max") == 0,
            "Resource ceiling or OOM event")
    mc, mp, sc, tc, tp = (number(read(name)) for name in
        ("memory.current", "memory.peak", "memory.swap.current", "pids.current", "pids.peak"))
    require(0 < mc <= mp <= MEMORY and sc == 0 and 0 < tc <= tp <= TASKS,
            "Observed resource usage exceeds caps")
    return Sample(mc, mp, sc, tc, tp, cpu["usage_usec"], cpu["throttled_usec"], cpu["nr_throttled"])


def bundle_paths(gate):
    return [(gate.ENGINE, gate.ENGINE_SHA256, 43243312),
            (Path("/models/blobs")/("sha256-"+gate.DIGEST), gate.DIGEST, gate.MANIFEST_BYTES),
            *((Path("/models/blobs")/("sha256-"+digest), digest,size) for _,digest,size in gate.LAYERS)]


def sandbox_command(decoy, bundle, *, hold):
    from nexus import library_knowledge_semantic_artifacts as gate
    expected = bundle_paths(gate)
    actual = (bundle.engine, *bundle.artifacts)
    require(len(actual) == len(expected)
            and all(a.sha256 == digest and a.identity[2] == size
                    for a,(_,digest,size) in zip(actual,expected)),
            "Unexpected exact bundle identity")
    cmd = ["/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns",
           "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv",
           "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
           "--setenv", "LC_ALL", "C", "--setenv", "NEXUS_HOST_NETNS",
           os.readlink("/proc/self/ns/net"), "--setenv", "NEXUS_SEMANTIC_DECOY", str(decoy),
           "--ro-bind", "/usr/bin", "/usr/bin", "--ro-bind", "/usr/lib", "/usr/lib",
           "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
           "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
           "--size", str(64*1024**2), "--tmpfs", "/tmp",
           "--dir", "/qualify", "--dir", "/qualify/nexus",
           "--dir", "/models", "--dir", "/models/blobs",
           "--dir", "/models/manifests-v2", "--dir", "/models/manifests-v2/ollama.com",
           "--dir", "/models/manifests-v2/ollama.com/library",
           "--dir", "/models/manifests-v2/ollama.com/library/nomic-embed-text"]
    for artifact,(path,_,_) in zip(actual,expected):
        cmd.extend(("--ro-bind-fd",str(artifact.fd),str(path)))
    cmd.extend(("--symlink","../../../../blobs/sha256-"+gate.DIGEST,"/models/"+gate.TAG))
    for name in ("__init__.py", "library_media_translation.py", "library_media_subtitles.py",
                 "library_media_translation_artifacts.py", "library_knowledge_semantic_artifacts.py"):
        cmd.extend(("--ro-bind",str(PKG/name),"/qualify/nexus/"+name))
    cmd.extend(("--ro-bind",str(SCRIPT),"/qualify/worker.py","--remount-ro","/",
                "--chdir","/tmp","--","/usr/bin/python3","-I","-S","/qualify/worker.py","--inside"))
    if hold:
        cmd.append("--hold")
    return cmd


def inside(hold):
    sys.path.insert(0, "/qualify")
    from nexus import library_knowledge_semantic_artifacts as gate
    from nexus import library_media_translation_artifacts as art
    host = os.environ.get("NEXUS_HOST_NETNS","")
    decoy = os.environ.get("NEXUS_SEMANTIC_DECOY","")
    require(re.fullmatch(r"net:\[\d+\]",host) is not None
            and os.readlink("/proc/self/ns/net") != host
            and {name for _,name in socket.if_nameindex()} == {"lo"},
            "Expected separate loopback-only network")
    require(decoy.startswith("/tmp/nexus-semantic-host-") and not Path(decoy).exists()
            and all(not Path(p).exists() for p in ("/home","/run/user","/sys","/dev/dri","/dev/nvidia0","/var/lib/ollama")),
            "Unexpected host-private filesystem or GPU")
    status = dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(status.get("NoNewPrivs","").strip()=="1"
            and int(status.get("CapEff","1").strip(),16)==0,
            "Unexpected privileges")
    for fd in os.listdir("/proc/self/fd"):
        if int(fd)>2:
            try:
                os.fstat(int(fd))
            except OSError:
                continue
            raise RuntimeError("Unexpected inherited descriptor")
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    os.umask(0o077)
    paths = bundle_paths(gate)
    tag = Path("/models")/gate.TAG
    require(tag.is_symlink() and os.readlink(tag)==art.tag_target(gate.DIGEST)
            and tag.resolve(strict=True)==paths[1][0]
            and {p.name for p in Path("/models/blobs").iterdir()}=={p.name for p,_,_ in paths[1:]},
            "Unexpected private model layout")
    for path,digest,size in paths:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        try:
            require(os.fstatvfs(fd).f_flag & os.ST_RDONLY and not os.access(path,os.W_OK)
                    and art.hash_fd(fd,size)==digest,"Read-only mounted artifact mismatch")
        finally:
            os.close(fd)
    # No invocation of Ollama, no model loading. A sleeping Python probe is
    # deliberately used to exercise supervisor STOP and process cleanup.
    print(READY.decode("ascii").strip(),flush=True)
    if hold:
        time.sleep(60)
        raise RuntimeError("STOP challenge was not interrupted")


def ready(process, stop, deadline):
    data=bytearray()
    while len(data)<len(READY):
        if stop():
            raise InterruptedError("Semantic probe revoked")
        require(time.monotonic()<deadline,"Semantic probe readiness timed out")
        if not select.select([process.stdout],[],[],.1)[0]:
            continue
        part=os.read(process.stdout.fileno(),len(READY)+1-len(data))
        require(bool(part),"Semantic probe closed before readiness")
        data.extend(part)
        require(READY.startswith(data),"Unexpected semantic probe frame")
    require(bytes(data)==READY,"Unexpected semantic probe frame")


def wait_empty(group):
    from qualify_library_acquisition_resources import singleton
    deadline=time.monotonic()+5
    while True:
        try:
            singleton(group,os.getpid())
            return
        except RuntimeError:
            require(time.monotonic()<deadline,"Sandbox descendants not collected")
            time.sleep(.05)


def probe(decoy,bundle,group,stop,*,hold,on_ready):
    if stop():
        raise InterruptedError("Semantic probe revoked before launch")
    cmd=sandbox_command(decoy,bundle,hold=hold)
    process=subprocess.Popen(cmd,cwd="/",env={"PATH":"/usr/bin","LC_ALL":"C"},
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,close_fds=True,
        pass_fds=(bundle.engine.fd,*(x.fd for x in bundle.artifacts)))
    try:
        require(Path(f"/proc/{process.pid}/cgroup").read_text().splitlines()==["0::"+group_path(os.getuid())],
                "Sandbox outside dedicated cgroup")
        ready(process,stop,time.monotonic()+30)
        if stop():
            raise InterruptedError("Semantic probe revoked")
        snapshot(group)
        if hold:
            require(process.poll() is None and str(process.pid) in (group/"cgroup.procs").read_text().split(),
                    "Held probe not live in capped group")
        on_ready()
        if stop():
            raise InterruptedError("Semantic probe revoked")
        require(not hold and process.wait(timeout=5)==0,
                "Semantic probe did not exit normally")
        wait_empty(group)
        require(select.select([process.stdout],[],[],.5)[0]
                and not os.read(process.stdout.fileno(),1),"Unexpected probe trailer or open pipe")
    finally:
        try:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        finally:
            process.stdout.close()
            wait_empty(group)


def probe_sequence(guardian,decoy,bundle,group):
    """Exercise the real Guardian's epoch and STOP API over fixed probes."""
    epoch=guardian.epoch
    def stop():
        return guardian.status()["stopped"] or guardian.epoch!=epoch

    probe(decoy,bundle,group,stop,hold=False,on_ready=lambda:None)
    print("PASS: exact read-only FD mounts, loopback-only namespace, no host paths/GPU/inherited descriptors",flush=True)
    try:
        probe(decoy,bundle,group,stop,hold=True,on_ready=lambda:guardian.set_stopped(True))
    except InterruptedError:
        require(stop() and guardian.status()["stopped"],"Missing Guardian STOP")
    else:
        raise RuntimeError("Synthetic STOP challenge did not interrupt")

    def must_deny(label):
        try:
            probe(decoy,bundle,group,stop,hold=False,on_ready=lambda:None)
        except InterruptedError:
            return
        raise RuntimeError(label)

    must_deny("Stopped Guardian admitted new probe")
    guardian.set_stopped(False)
    require(not guardian.status()["stopped"] and stop()
            and guardian.audit(action="guardian.stop")
            and guardian.audit(action="guardian.resume"),"Old epoch revived or missing control audit")
    must_deny("Revoked epoch admitted probe after resume")
    require(decoy.read_bytes()==b"private synthetic decoy","Host decoy changed")
    print("PASS: Guardian STOP terminated held synthetic probe; new launch denied, stale epoch revoked",flush=True)


def service(models_dir):
    sys.path.insert(0,str(PKG.parent))
    from qualify_library_acquisition_resources import fields, singleton, delta
    from nexus import library_knowledge_semantic_artifacts as gate
    from nexus.guardian import Policy, RuntimeGuardian
    expected=group_path(os.getuid())
    require(os.getuid()!=0 and Path("/proc/self/cgroup").read_text().splitlines()==["0::"+expected],
            "Expected dedicated user cgroup")
    cmd=["/usr/bin/systemctl","--user","show",UNIT]
    for key in (*MANAGER,"InvocationID","MainPID","ControlGroup","ActiveState"):
        cmd.extend(("-p",key))
    rec=fields(subprocess.check_output(cmd,text=True,timeout=10,env=environment()),"=")
    manager_check(rec,pid=os.getpid(),invocation=os.environ.get("INVOCATION_ID"),path=expected)
    group=CGROOT/expected.lstrip("/")
    singleton(group,os.getpid())
    before=snapshot(group)
    started=time.monotonic()
    print("PASS: exact manager/kernel caps: RAM=2GiB, CPU=100%, swap=0, tasks=64",flush=True)
    with gate.pinned_bundle(models_dir) as bundle:
        with tempfile.TemporaryDirectory(prefix="nexus-semantic-host-",dir="/tmp") as tmp:
            decoy=Path(tmp)/"private.txt"
            decoy.write_bytes(b"private synthetic decoy")
            guardian=RuntimeGuardian(Path(tmp)/"guardian.sqlite",
                     Policy(allowed=frozenset({"guardian.stop","guardian.resume"})))
            probe_sequence(guardian,decoy,bundle,group)
    singleton(group,os.getpid())
    metrics=delta(before,snapshot(group))
    metrics["wall_seconds"]=round(time.monotonic()-started,3)
    print("GROUP RESOURCE METRICS:",json.dumps(metrics,sort_keys=True),flush=True)
    print("PASS: exact artifacts preserved; no OOM/ceiling events or live descendants",flush=True)


def launch(models_dir):
    require(os.getuid()!=0 and models_dir and models_dir.is_absolute()
            and models_dir.resolve(strict=True)==models_dir
            and models_dir!=Path("/")
            and not any(models_dir.is_relative_to(Path(x)) for x in ("/usr/bin","/usr/lib")),
            "Explicit canonical models directory outside runtime mounts required")
    available=re.search(r"^MemAvailable:\s+(\d+) kB$",Path("/proc/meminfo").read_text(),re.MULTILINE)
    require(available and int(available[1])*1024>=3*1024**3,"Need at least 3GiB available RAM")
    env=environment()
    path=CGROOT/group_path(os.getuid()).lstrip("/")
    def listed():
        return bool(subprocess.check_output(["/usr/bin/systemctl","--user","list-units",
            "--all","--plain","--no-legend",UNIT],env=env,text=True,timeout=5).strip())
    require(not listed() and not path.exists(),"Existing semantic qualification unit")
    cmd=["/usr/bin/systemd-run","--user","--wait","--pipe","--collect","--unit="+UNIT,
         "--slice=app.slice","--service-type=exec",*("-p"+p for p in PROPERTIES),
         "/usr/bin/python3",str(SCRIPT),"--service","--models-dir",str(models_dir)]
    try:
        result=subprocess.run(cmd,check=False,env=env,timeout=RUNTIME+30)
    finally:
        deadline=time.monotonic()+10
        while listed() or path.exists():
            require(time.monotonic()<deadline,"Semantic qualification collection unconfirmed")
            time.sleep(.2)
        print("PASS: semantic qualification unit and cgroup collected",flush=True)
    require(result.returncode==0,"Semantic isolation qualification failed")
    print("=== V1.2.8 R3d ISOLATION PREFLIGHT PASS (NO INFERENCE) ===")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--inside",action="store_true",help=argparse.SUPPRESS)
    mode.add_argument("--service",action="store_true",help=argparse.SUPPRESS)
    p.add_argument("--hold",action="store_true",help=argparse.SUPPRESS)
    p.add_argument("--models-dir",type=Path)
    args=p.parse_args()
    require((args.inside and args.models_dir is None) or
            (not args.inside and args.models_dir is not None and not args.hold),"Invalid probe mode")
    if args.inside:
        inside(args.hold)
    elif args.service:
        service(args.models_dir)
    else:
        launch(args.models_dir)


if __name__=="__main__":
    main()
