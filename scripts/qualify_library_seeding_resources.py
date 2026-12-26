#!/usr/bin/env python3
"""R6 generated-only seeding process, contention and resource qualification.

Default: transient user systemd service in a separate network namespace.
--fixture-only exercises real local sockets, SQLite, Guardian and child cleanup
without claiming kernel resource or network namespace qualification.
"""
import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import sqlite3
from struct import pack
import subprocess
import sys
import tempfile
import threading
import time

from qualify_library_acquisition_resources import (
    CGROOT, SYSTEMCTL, PROPERTIES, MANAGER, RUNTIME, snapshot, singleton,
    delta, fields, require,
)
from qualify_library_torrent_relay import check_namespace
from nexus.guardian import Policy, RuntimeGuardian
from nexus import library_seeding_fixture as f
from nexus import library_seeding_guardian as g
from nexus import library_seeding_queue as q
from nexus.library_quarantine_worker import worker_lease, WorkerBusy
from nexus.library_seeding_state import State

SCRIPT = str(Path(__file__).resolve())
UNIT = "nexus-seeding-resource-qualification.service"
STOP_ID, CRASH_ID, CONTENDER = "a"*32, "b"*32, "c"*32
PEER = b"-NX1250-TEST-RECV123"
DATA = f.fixture_bytes()
MANIFEST = f.torrent.parse_fixture(f.fixture_metainfo())
BLOCK = f.torrent.BLOCK
POLICY = Policy(frozenset({g.PLAN,g.READ,f.QUALIFY,f.RECOVER_FIXTURE,
                         "guardian.stop","guardian.resume"}),
                frozenset({g.REDISTRIBUTION,f.UPLOAD}))
NO_CANCEL = lambda: False
PREFIX = f._HEADER + MANIFEST.info_hash + f._SENDER + pack(">IBB",2,5,224) + pack(">IB",1,1)


def body(index):
    return DATA[index*BLOCK:(index+1)*BLOCK]


def request(index):
    return pack(">IBIII",13,6,index,0,len(body(index)))


def response(index):
    return pack(">IBII",9+len(body(index)),7,index,0)+body(index)


def expected(count):
    return PREFIX+b"".join(response(i) for i in range(count))


def private_root(root):
    st = root.lstat()
    require(root.is_absolute() and root.resolve()==root and root.name.startswith("nexus-seeding-r6-")
            and root.is_dir() and not root.is_symlink() and st.st_uid==os.getuid()
            and st.st_mode & 0o077 == 0,"Expected private synthetic scratch root")


def controller(root):
    return RuntimeGuardian(root/"guardian.sqlite", POLICY, shared_control=True)


@contextmanager
def store(root):
    path=root/"queue"
    with closing(sqlite3.connect(path/"seeding.sqlite",timeout=.15)) as db:
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            yield db,fd
        finally:
            os.close(fd)


@contextmanager
def pair(count):
    server,reader=socket.socketpair()
    with server,reader:
        reader.settimeout(8)
        reader.sendall(f._HEADER+MANIFEST.info_hash+PEER+pack(">IB",1,2)
                       +b"".join(request(i) for i in range(count)))
        yield f.Attempt(PEER,server),reader


def upload(guardian,db,fd,request_id,attempt):
    plan=q._get(db,request_id)
    token=guardian.approve(f.UPLOAD,f.approval_scope(plan.intent,plan.revision,attempt))
    return f.guarded_upload_fixture(guardian,db,fd,request_id,plan.revision,
                                    attempt=attempt,approval=token,cancelled=NO_CANCEL)


def drain(reader):
    data=bytearray()
    while True:
        try:
            part=reader.recv(65536)
        except ConnectionResetError:
            break
        if not part:
            break
        data.extend(part)
        require(len(data)<=len(expected(3)),"Fixture wire budget exceeded")
    return bytes(data)


def account(guardian,db,request_id):
    return f.guarded_fixture_account(guardian,db,request_id,cancelled=NO_CANCEL)


def worker(root,request_id):
    """One actual sender and a separate reader thread inside this process."""
    private_root(root)
    require(request_id in (STOP_ID,CRASH_ID),"Unexpected worker fixture ID")
    guardian=controller(root)
    with store(root) as (db,fd), pair(1) as (attempt,reader):
        result=[]
        def observe():
            try:
                wire=bytearray()
                target=expected(1)
                while len(wire)<len(target):
                    part=reader.recv(len(target)-len(wire))
                    require(bool(part),"Premature fixture EOF")
                    wire.extend(part)
                require(bytes(wire)==target,"Receiver first piece mismatch")
                print("READY",flush=True)
                require(drain(reader)==b"","Unexpected additional frame after first piece")
                result.append(True)
            except BaseException as exc:
                result.append(exc)
        observer=threading.Thread(target=observe,daemon=False)
        observer.start()
        try:
            try:
                upload(guardian,db,fd,request_id,attempt)
            except (PermissionError,InterruptedError):
                require(guardian.status()["stopped"],"Worker failed without confirmed STOP")
            else:
                raise RuntimeError("Unexpected complete fixture while awaiting next request")
        finally:
            attempt.peer.close()
            observer.join(timeout=10)
        require(not observer.is_alive() and result==[True],"Receiver did not verify clean STOP")
        print("STOPPED",flush=True)


def ready(process,guardian,db,request_id):
    deadline=time.monotonic()+8
    readable,_,_=select.select([process.stdout],[],[],8)
    require(bool(readable) and process.stdout.readline()==b"READY\n",
            "Worker did not report receiver-verified first piece")
    while time.monotonic()<deadline:
        require(process.poll() is None,"Fixture worker exited early")
        state=account(guardian,db,request_id)
        if (state.charged,state.confirmed,state.active)==(BLOCK,BLOCK,1):
            return state
        time.sleep(.02)
    raise RuntimeError("First piece not durably checkpointed")


def expect_busy(fn):
    try:
        fn()
    except WorkerBusy:
        return
    raise RuntimeError("Concurrent fixture worker/recovery unexpectedly admitted")


def recover_and_retry(guardian,db,fd,request_id,prior):
    state=account(guardian,db,request_id)
    require(state==prior,"Interrupted fixture ledger changed unexpectedly")
    with worker_lease(fd):
        pass
    repaired=f.guarded_recover_fixture(guardian,db,fd,request_id,0,state.active_key,
                                       cancelled=NO_CANCEL)
    require((repaired.charged,repaired.confirmed,repaired.active,repaired.remaining)
            ==(BLOCK,BLOCK,0,len(DATA)),"Recovered quota mismatch")
    with pair(3) as (attempt,reader):
        receipt=upload(guardian,db,fd,request_id,attempt)
        require(drain(reader)==expected(3),"Retried fixture receiver mismatch")
        require(receipt.payload_bytes==len(DATA) and receipt.sha256==sha256(DATA).hexdigest()
                and not receipt.production_qualified,"Retried result mismatch")
    final=account(guardian,db,request_id)
    require((final.charged,final.confirmed,final.active,final.remaining,final.attempts)
            ==(BLOCK+len(DATA),BLOCK+len(DATA),0,0,2),"Cumulative ledger mismatch")
    require(q._get(db,request_id).state is State.PROPOSED,"Production state promoted")
    with pair(3) as (attempt,reader):
        try:
            upload(guardian,db,fd,request_id,attempt)
        except PermissionError:
            pass
        else:
            raise RuntimeError("Exhausted plan admitted")
        require(drain(reader)==b"","Exhausted plan emitted bytes")
    require(account(guardian,db,request_id)==final,"Exhausted plan mutated ledger")


def qualify(root,active_check=lambda pid:None,idle_check=lambda:None):
    private_root(root)
    require(not any(root.iterdir()),"Expected new empty fixture root")
    (root/"queue").mkdir(mode=0o700)
    RuntimeGuardian(root/"guardian.sqlite",POLICY)
    (root/"guardian.sqlite").chmod(0o600)
    guardian=controller(root)
    original=root/"original.bin"
    original.write_bytes(DATA)
    stamp=original.stat()
    with store(root) as (db,fd):
        q.initialize(db)
        for request_id in (STOP_ID,CRASH_ID,CONTENDER):
            intent=f.fixture_intent(request_id,PEER,max_upload_bytes=BLOCK+len(DATA),
                max_rate_bytes_per_sec=128*1024,max_runtime_seconds=24,
                expires_at=int(time.time())+300)
            g.guarded_enqueue(guardian,db,intent,
                approval=guardian.approve(g.REDISTRIBUTION,intent.scope()),cancelled=NO_CANCEL)
        with pair(3) as (attempt,reader):
            try:
                f.guarded_upload_fixture(guardian,db,fd,CONTENDER,0,attempt=attempt,
                    approval="invented",cancelled=NO_CANCEL)
            except PermissionError:
                pass
            else:
                raise RuntimeError("Unapproved fixture admitted")
            require(drain(reader)==b"" and account(guardian,db,CONTENDER).attempts==0,
                    "Unapproved peer received bytes or ledger changed")
        print("PASS: unauthorized peer received zero bytes",flush=True)
        for request_id in (STOP_ID,CRASH_ID):
            with subprocess.Popen([sys.executable,SCRIPT,"--worker",str(root),request_id],
                                  stdout=subprocess.PIPE,stderr=None) as process:
                try:
                    prior=ready(process,guardian,db,request_id)
                    active_check(process.pid)
                    with pair(3) as (attempt,reader):
                        expect_busy(lambda:upload(guardian,db,fd,CONTENDER,attempt))
                        require(drain(reader)==b"","Contender emitted bytes")
                    require(account(guardian,db,CONTENDER).charged==0,"Contender charged quota")
                    expect_busy(lambda:f.guarded_recover_fixture(guardian,db,fd,request_id,0,
                                                      prior.active_key,cancelled=NO_CANCEL))
                    print("PASS: live competing upload and recovery blocked; zero contender payload",flush=True)
                    if request_id==STOP_ID:
                        guardian.set_stopped(True)
                        out,_=process.communicate(timeout=8)
                        require(process.returncode==0 and out==b"STOPPED\n","Shared STOP not confirmed")
                        guardian.set_stopped(False)
                        print("PASS: cross-process Guardian STOP; first piece exact; no extra payload",flush=True)
                    else:
                        process.kill()
                        require(process.wait(timeout=5)==-signal.SIGKILL,"Expected genuine SIGKILL")
                        print("PASS: sender SIGKILL and process reaped",flush=True)
                    idle_check()
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
            # New SQLite connection after operating system process teardown.
            with store(root) as (reopened,recovery_fd):
                recover_and_retry(guardian,reopened,recovery_fd,request_id,prior)
            idle_check()
            print("PASS: reopen, no residual lease, passive recovery, new approval, exact replay and cumulative quota",flush=True)
        require(len(guardian.audit(action=f.UPLOAD,decision="allow",limit=20))==4 and
                len(guardian.audit(action=f.RECOVER_FIXTURE,decision="allow",limit=20))>=2 and
                guardian.audit(action="guardian.stop",decision="allow") and
                guardian.audit(action="guardian.resume",decision="allow"),"Guardian audit missing")
        require(account(guardian,db,CONTENDER).attempts==0,"Contender changed")
    now=original.stat()
    require(original.read_bytes()==DATA and (stamp.st_ino,stamp.st_size,stamp.st_mtime_ns)
            ==(now.st_ino,now.st_size,now.st_mtime_ns),"Synthetic original altered")
    print("PASS: original preserved; Guardian audit; SHA-256:",sha256(DATA).hexdigest(),flush=True)


def group_path(uid):
    require(type(uid) is int and uid>0,"Regular host user required")
    return f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{UNIT}"


def bind_group(uid,text):
    path=group_path(uid)
    require(text.splitlines()==["0::"+path],"Unexpected qualification cgroup")
    return path


def manager_binding(record,uid,pid,invocation):
    require(re.fullmatch(r"[0-9a-f]{32}",invocation or "") is not None
            and record.get("InvocationID")==invocation
            and record.get("MainPID")==str(pid) and record.get("ControlGroup")==group_path(uid)
            and record.get("ActiveState")=="active"
            and all(record.get(k)==v for k,v in MANAGER.items()),
            "Systemd identity or resource policy mismatch")


def members(path,supervisor,worker_pid):
    require(supervisor!=worker_pid and
            set((path/"cgroup.procs").read_text().split())=={str(supervisor),str(worker_pid)}
            and not any(p.is_dir() for p in path.iterdir()),
            "Unexpected live process or nested cgroup")
    snapshot(path)


def run_fixture(*,path=None):
    start=time.monotonic()
    pid=os.getpid()
    if path is not None:
        singleton(path,pid)
        before=snapshot(path)
    # New private fixture only, never a user-selected volume.
    with tempfile.TemporaryDirectory(prefix="nexus-seeding-r6-") as directory:
        qualify(Path(directory).resolve(),
                active_check=(lambda worker:members(path,pid,worker)) if path is not None else lambda worker:None,
                idle_check=(lambda:singleton(path,pid)) if path is not None else lambda:None)
    if path is not None:
        singleton(path,pid)
        metrics=delta(before,snapshot(path))
        metrics["wall_seconds"]=round(time.monotonic()-start,3)
        require(metrics["wall_seconds"]<RUNTIME,"Qualification elapsed budget exceeded")
        print("GROUP RESOURCE METRICS:",json.dumps(metrics,sort_keys=True),flush=True)
        print("PASS: no ceiling/OOM events; only supervisor remains",flush=True)
    else:
        print("NOTE: local fixture only; cgroup and namespace not qualified",flush=True)


def validate_ipv4_routes(text):
    """Validate the JSON IPv4 route dump from all tables in this namespace."""
    require(isinstance(text,str) and len(text)<=65536,"Invalid route evidence size")

    def unique(pairs):
        result={}
        for key,value in pairs:
            require(key not in result,"Duplicate IPv4 route field")
            result[key]=value
        return result

    try:
        routes=json.loads(text,object_pairs_hook=unique)
    except (ValueError,RecursionError) as exc:
        raise RuntimeError("Malformed IPv4 netlink route evidence") from exc
    require(type(routes) is list and len(routes)<=32,"Invalid IPv4 route list")
    allowed={"dst","dev","type","table","protocol","scope","prefsrc","flags","metric"}
    loopback=IPv4Network("127.0.0.0/8")
    for index,row in enumerate(routes,1):
        # Fail closed on gateway, nexthop, multipath, encap and unknown fields.
        require(type(row) is dict and set(row)<=allowed,
                f"Unsupported IPv4 route attributes at row {index}")
        require(row.get("dev")=="lo",f"Non-loopback IPv4 route at row {index}")
        require(row.get("type","unicast") in ("unicast","local","broadcast"),
                f"Unsupported IPv4 route type at row {index}")
        require(row.get("table","main") in ("main","local",254,255),
                f"Unexpected IPv4 route table at row {index}")
        require(row.get("protocol","kernel")=="kernel" and
                row.get("scope","link") in ("host","link"),
                f"Unexpected IPv4 route provenance at row {index}")
        flags=row.get("flags",[])
        require(type(flags) is list and all(type(flag) is str and flag=="linkdown"
                                            for flag in flags),
                f"Unexpected IPv4 route flags at row {index}")
        metric=row.get("metric",0)
        require(type(metric) is int and 0<=metric<=2**32-1,
                f"Invalid IPv4 route metric at row {index}")
        try:
            # Strings only, reject default and noncanonical prefixes.
            dst=row.get("dst")
            require(type(dst) is str and re.fullmatch(
                        r"[0-9]{1,3}(?:\.[0-9]{1,3}){3}(?:/(?:[0-9]|[12][0-9]|3[0-2]))?",dst),
                    f"Invalid IPv4 destination at row {index}")
            network=IPv4Network(dst,strict=True)
            if "prefsrc" in row:
                require(type(row["prefsrc"]) is str and
                        IPv4Address(row["prefsrc"]) in loopback,
                        f"Nonlocal IPv4 preferred source at row {index}")
        except ValueError as exc:
            raise RuntimeError(f"Invalid IPv4 route prefix at row {index}") from exc
        require(network.subnet_of(loopback),
                f"Nonlocal IPv4 destination at row {index}")
    return len(routes)


def read_ipv4_routes():
    """Ask the kernel via trusted iproute2, not the procfs text formatter."""
    check_namespace()
    try:
        raw=subprocess.check_output(
            ["/usr/bin/ip","-j","-4","route","show","table","all"],
            text=True,timeout=5,env={"LC_ALL":"C","PATH":"/usr/bin:/bin"},
            stderr=subprocess.DEVNULL)
    except (OSError,subprocess.SubprocessError,UnicodeError) as exc:
        raise RuntimeError("IPv4 netlink query failed; qualification denied") from exc
    check_namespace()
    return validate_ipv4_routes(raw)


def no_new_privileges(status):
    values = [line.split(":",1)[1].strip() for line in status.splitlines()
              if line.startswith("NoNewPrivs:")]
    require(values == ["1"], "NoNewPrivileges missing or ambiguous")


def inside(uid):
    check_namespace()
    path=CGROOT/bind_group(uid,Path("/proc/self/cgroup").read_text()).lstrip("/")
    no_new_privileges(Path("/proc/self/status").read_text())
    routes=read_ipv4_routes()
    print(f"PASS: separate network namespace, loopback only, no external IPv4 route "
          f"(local routes={routes}), NoNewPrivileges",flush=True)
    run_fixture(path=path)


def service():
    uid=os.getuid()
    group=bind_group(uid,Path("/proc/self/cgroup").read_text())
    env={**os.environ,"LC_ALL":"C","XDG_RUNTIME_DIR":f"/run/user/{uid}"}
    cmd=[SYSTEMCTL,"--user","show",UNIT]
    for key in (*MANAGER,"InvocationID","MainPID","ControlGroup","ActiveState"):
        cmd.extend(("-p",key))
    record=fields(subprocess.check_output(cmd,text=True,timeout=10,env=env),"=")
    manager_binding(record,uid,os.getpid(),os.environ.get("INVOCATION_ID"))
    snapshot(CGROOT/group.lstrip("/"))
    singleton(CGROOT/group.lstrip("/"),os.getpid())
    print("PASS: exact manager and kernel resource caps; memory=768MiB, swap=0, CPU=50%, tasks=64",flush=True)
    env["NEXUS_HOST_NETNS"]=os.readlink("/proc/self/ns/net")
    argv=["/usr/bin/unshare","--user","--map-root-user","--net",
          sys.executable,SCRIPT,"--inside",str(uid)]
    os.execve(argv[0],argv,env)


def listed(env):
    return bool(subprocess.check_output([SYSTEMCTL,"--user","list-units","--all","--plain",
        "--no-legend",UNIT],text=True,timeout=5,env=env).strip())


def launch():
    uid=os.getuid()
    path=CGROOT/group_path(uid).lstrip("/")
    env={**os.environ,"LC_ALL":"C"}
    require(not listed(env) and not path.exists(),"Qualification already active; no replacement")
    cmd=["/usr/bin/systemd-run","--user","--wait","--pipe","--collect",
         "--unit="+UNIT,"--slice=app.slice","--service-type=exec"]
    cmd.extend("-p"+prop for prop in PROPERTIES)
    cmd.extend((sys.executable,SCRIPT,"--service"))
    subprocess.run(cmd,check=True,timeout=RUNTIME+30,env=env)
    deadline=time.monotonic()+10
    while listed(env) or path.exists():
        require(time.monotonic()<deadline,"Qualification service/cgroup not collected")
        time.sleep(.2)
    print("PASS: systemd service and cgroup collected",flush=True)
    print("=== V1.2.5 R6 RESOURCE QUALIFICATION PASS ===",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--fixture-only",action="store_true")
    mode.add_argument("--service",action="store_true",help=argparse.SUPPRESS)
    mode.add_argument("--inside",type=int,help=argparse.SUPPRESS)
    mode.add_argument("--worker",nargs=2,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.worker:
        worker(Path(args.worker[0]),args.worker[1])
    elif args.inside is not None:
        inside(args.inside)
    elif args.service:
        service()
    elif args.fixture_only:
        run_fixture()
        print("=== V1.2.5 R6 LOCAL FIXTURE PASS ===",flush=True)
    else:
        launch()


if __name__=="__main__":
    main()
