#!/usr/bin/env python3
"""R3 generated-only media qualification in rootless bwrap + capped user service."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import resource
import socket
import subprocess
import sys
import tempfile
import time

SCRIPT = Path(__file__).resolve()
UNIT = "nexus-media-resource-qualification.service"
PKG = SCRIPT.parents[1] / "apps/backend/nexus"
PYTHON = "/usr/bin/python3"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def report_fixture():
    from nexus.library_media_tools import qualify_fixture
    with tempfile.TemporaryDirectory(prefix="nexus-media-r3-") as tmp:
        result = qualify_fixture(Path(tmp), cancelled=lambda: False)
    print(json.dumps(asdict(result), sort_keys=True), flush=True)
    print("PASS: exact generated audio samples and SRT cue timing; originals preserved", flush=True)


def inside():
    sys.path.insert(0, "/qualify")
    host = os.environ.get("NEXUS_HOST_NETNS", "")
    decoy = os.environ.get("NEXUS_MEDIA_DECOY", "")
    require(re.fullmatch(r"net:\[\d+\]", host) is not None
            and os.readlink("/proc/self/ns/net") != host,
            "Expected separate network namespace")
    require({name for _, name in socket.if_nameindex()} <= {"lo"},
            "Unexpected network interface")
    require(decoy.startswith("/tmp/nexus-media-host-") and not Path(decoy).exists(),
            "Host private decoy visible")
    require(not Path("/home").exists() and not Path("/run/user").exists()
            and not Path("/sys").exists(), "Unexpected host filesystem exposure")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    require(status.get("NoNewPrivs", "").strip() == "1"
            and int(status.get("CapEff", "1").strip(), 16) == 0,
            "Privilege isolation unavailable")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (4*1024*1024, 4*1024*1024))
    print("PASS: separate network namespace, loopback only, private filesystem, no capabilities", flush=True)
    report_fixture()
    print("=== R3 SANDBOX MEDIA FIXTURE PASS ===", flush=True)


def sandbox_command(decoy):
    argv = ["/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent",
            "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
            "--setenv", "LC_ALL", "C", "--setenv", "NEXUS_HOST_NETNS", os.readlink("/proc/self/ns/net"),
            "--setenv", "NEXUS_MEDIA_DECOY", str(decoy),
            "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev",
            "--size", str(32*1024*1024), "--tmpfs", "/tmp", "--dir", "/qualify",
            "--dir", "/qualify/nexus"]
    for link in ("/lib", "/lib64"):
        if os.path.exists(link):
            target=os.path.realpath(link)
            require(target in ("/usr/lib", "/usr/lib64"), "Unsupported host library layout")
            argv.extend(("--symlink", target.removeprefix("/"), link))
    for name in ("__init__.py", "library_media_tools.py", "library_media_subtitles.py"):
        argv.extend(("--ro-bind", str(PKG/name), "/qualify/nexus/"+name))
    argv.extend(("--ro-bind", str(SCRIPT), "/qualify/worker.py", "--chdir", "/tmp", "--",
                 PYTHON, "-I", "-S", "/qualify/worker.py", "--inside"))
    return argv


def expected_path(uid):
    return f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{UNIT}"


def environment():
    uid=os.getuid()
    return {"PATH":"/usr/bin", "LC_ALL":"C", "XDG_RUNTIME_DIR":f"/run/user/{uid}",
            "DBUS_SESSION_BUS_ADDRESS":f"unix:path=/run/user/{uid}/bus"}


def service():
    sys.path.insert(0, str(PKG.parent))
    from qualify_library_acquisition_resources import CGROOT, MANAGER, fields, snapshot, singleton, delta
    uid=os.getuid()
    group=expected_path(uid)
    require(uid!=0 and Path("/proc/self/cgroup").read_text().splitlines()==["0::"+group],
            "Expected dedicated regular user cgroup")
    cmd=["/usr/bin/systemctl","--user","show",UNIT]
    for key in (*MANAGER,"InvocationID","MainPID","ControlGroup","ActiveState"):
        cmd.extend(("-p",key))
    record=fields(subprocess.check_output(cmd,text=True,timeout=10,env=environment()),"=")
    invocation=os.environ.get("INVOCATION_ID","")
    require(re.fullmatch(r"[a-f0-9]{32}",invocation) is not None
            and record.get("InvocationID")==invocation
            and record.get("MainPID")==str(os.getpid())
            and record.get("ControlGroup")==group and record.get("ActiveState")=="active"
            and all(record.get(k)==v for k,v in MANAGER.items()), "Systemd policy mismatch")
    path=CGROOT/group.lstrip("/")
    singleton(path,os.getpid())
    before=snapshot(path)
    print("PASS: exact cgroup limits; memory=768MiB, swap=0, CPU=50%, tasks=64",flush=True)
    with tempfile.TemporaryDirectory(prefix="nexus-media-host-", dir="/tmp") as tmp:
        decoy=Path(tmp)/"private.txt"
        decoy.write_text("generated host-only decoy")
        # Inherits exact capped service; bwrap blocks host paths/net. Output
        # from the trusted Python supervisor only; tool streams bounded inside.
        process=subprocess.Popen(sandbox_command(decoy),env={"PATH":"/usr/bin","LC_ALL":"C"},
                                 stdin=subprocess.DEVNULL,close_fds=True,cwd="/")
        try:
            require(Path(f"/proc/{process.pid}/cgroup").read_text().splitlines()==["0::"+group],
                    "Sandbox launcher outside capped cgroup")
            require(process.wait(timeout=95)==0,"Isolated media fixture failed")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        require(decoy.read_text()=="generated host-only decoy","Host decoy changed")
    singleton(path,os.getpid())
    print("GROUP RESOURCE METRICS:",json.dumps(delta(before,snapshot(path)),sort_keys=True),flush=True)
    print("PASS: no OOM/ceiling events or remaining descendants",flush=True)


def launch():
    sys.path.insert(0, str(PKG.parent))
    from qualify_library_acquisition_resources import CGROOT, PROPERTIES, RUNTIME
    uid=os.getuid()
    require(uid!=0,"Run as regular user, without sudo")
    path=CGROOT/expected_path(uid).lstrip("/")
    env=environment()
    def listed():
        return bool(subprocess.check_output(["/usr/bin/systemctl","--user","list-units","--all",
            "--plain","--no-legend",UNIT],text=True,timeout=5,env=env).strip())
    require(not listed() and not path.exists(),"Existing qualification unit; no replacement")
    for tool in (PYTHON,"/usr/bin/bwrap","/usr/bin/ffmpeg","/usr/bin/ffprobe"):
        require(os.access(tool,os.X_OK),"Required local executable missing: "+tool)
    command=["/usr/bin/systemd-run","--user","--wait","--pipe","--collect",
             "--unit="+UNIT,"--slice=app.slice","--service-type=exec"]
    command.extend("-p"+p for p in PROPERTIES)
    command.extend((PYTHON,str(SCRIPT),"--service"))
    subprocess.run(command,check=True,env=env,timeout=RUNTIME+30)
    deadline=time.monotonic()+10
    while listed() or path.exists():
        require(time.monotonic()<deadline,"Media unit/cgroup cleanup unconfirmed")
        time.sleep(.2)
    print("PASS: systemd service and cgroup collected",flush=True)
    print("=== V1.2.6 R3 MEDIA RESOURCE PASS ===",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--fixture-only",action="store_true")
    group.add_argument("--service",action="store_true",help=argparse.SUPPRESS)
    group.add_argument("--inside",action="store_true",help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.inside:
        inside()
    elif args.service:
        service()
    elif args.fixture_only:
        sys.path.insert(0,str(PKG.parent))
        report_fixture()
        print("NOTE: synthetic local functional test only; isolation/cgroup not qualified",flush=True)
    else:
        launch()


if __name__=="__main__":
    main()
