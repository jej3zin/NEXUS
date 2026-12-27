#!/usr/bin/env python3
"""Fixed R4a embedding and R4b synthetic ranking/STOP in the R3d CPU profile."""
import argparse
import base64
from contextlib import closing, redirect_stdout
from hashlib import sha256
import http.client
import json
from math import fsum
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

SCRIPT=Path(__file__).resolve()
PKG=SCRIPT.parents[1]/"apps/backend/nexus"
VERSION="0.40.25"
MODEL="nomic-embed-text:latest"
CONTEXT=2048
DIMENSIONS=768  # Proposed exact dimension; verify, never silently adapt.
TEXT="search_query: Como cultivar tomates em uma horta?"
CASES={
    "r4a": TEXT,
    "related": "search_document: Para produzir frutos do tomateiro, use terra fértil, boa luz solar e irrigação regular.",
    "related2": "search_document: O cultivo de tomateiros exige solo bem drenado, regas regulares e exposição ao sol.",
    "contrast": "search_document: A troca de um pneu de bicicleta exige uma câmara de ar e ferramentas adequadas.",
    "cancel": "search_query: Quais os cuidados de uma horta com pouca luz?",
}
RANK_CASES=("r4a","related","related2","contrast")
# R5a embeds canonical JSONL records, not stripped or rewritten text.
SOURCE_CASES=("source-related","source-related2","source-contrast")
CASES.update({key:json.dumps({"text":CASES[key.removeprefix("source-")]},
    ensure_ascii=False,sort_keys=True,separators=(",",":")) for key in SOURCE_CASES})
MAX_ENVELOPE=128*1024
PORT=11434
ACTIONS=("library.knowledge.semantic.execute.fixture","models.read","models.embed","resources.read")


def require(ok,label):
    if not ok:
        raise RuntimeError(label)


def fixed_body(case="r4a"):
    require(case in CASES,"Unknown fixed case")
    return json.dumps(dict(model=MODEL,input=CASES[case],truncate=False,keep_alive="0s",
        options=dict(num_ctx=CONTEXT,num_gpu=0,num_thread=2)),
        ensure_ascii=True,separators=(",",":"),sort_keys=True,allow_nan=False).encode("ascii")


def fixture_item(case="r4a"):
    from nexus import library_knowledge_semantic_artifacts as gate
    from nexus import library_knowledge_semantic_plan as plan
    from nexus import library_knowledge_semantic_rank as ranker
    from nexus import library_knowledge_semantic_worker as worker
    profile=plan.EmbeddingProfile("ollama",gate.MODEL,gate.DIGEST,CONTEXT,DIMENSIONS)
    plan_identity=sha256(b"nexus-r4a-fixed-synthetic-wire-probe-v1").hexdigest()
    require(case in CASES,"Unknown fixed case")
    if case!="r4a":
        plan_identity=sha256(b"nexus-r4b-fixed-query-passage-v1").hexdigest()
    text=CASES[case]
    request=ranker._request(plan_identity,profile,sha256(text.encode("utf-8")).hexdigest(),None)
    return worker.Input(request,text)


def sandbox_command(decoy,bundle,wire_digest,*,case="r4a",hold_source=False):
    import qualify_library_semantic_isolation as iso
    require(wire_digest==sha256(fixed_body(case)).hexdigest(),"Unexpected fixed fixture wire digest")
    require(not hold_source or case in SOURCE_CASES,"Only fixed source cases can be held")
    cmd=iso.sandbox_command(decoy,bundle,hold=False)
    marker=cmd.index("--remount-ro")
    # Keep the R3d worker for the exact mounted-artifact checks. Only mount
    # this additional fixed qualification script and an empty legacy directory.
    cmd[marker:marker]=["--dir","/models/manifests","--ro-bind",str(SCRIPT),"/qualify/native.py"]
    tail=cmd.index("--")
    require(cmd[tail+1:]==["/usr/bin/python3","-I","-S","/qualify/worker.py","--inside"],
            "Unexpected R3d sandbox command")
    cmd[tail+1:]=["/usr/bin/python3","-I","-S","/qualify/native.py","--inside",
                 "--wire-sha256",wire_digest]
    if case!="r4a":
        cmd.extend(("--case",case))
    if hold_source:
        cmd.append("--hold-source")
    return cmd


def local_http(path,*,body=None,timeout=5,limit=MAX_ENVELOPE,sent=None,case="r4a"):
    require((path in ("/api/version","/api/tags") and body is None and sent is None)
            or (path=="/api/embed" and body==fixed_body(case)),"Unexpected fixture endpoint or input")
    with closing(http.client.HTTPConnection("127.0.0.1",PORT,timeout=timeout)) as conn:
        conn.request("GET" if body is None else "POST",path,body=body,
                     headers={"Accept":"application/json","Content-Type":"application/json"})
        if sent is not None:
            sent()
        response=conn.getresponse()
        raw=response.read(limit+1)
        require(0<len(raw)<=limit,"Native response exceeds budget or is empty")
        return response.status,raw


def validate_inventory(version,inventory,manifest):
    require(type(version) is dict and version.get("version")==VERSION,"Ollama version mismatch")
    rows=inventory.get("models") if type(inventory) is dict else None
    require(type(rows) is list and len(rows)==1 and type(rows[0]) is dict
            and rows[0].get("name")==MODEL and rows[0].get("digest")==manifest,
            "Isolated model inventory mismatch")


def inside(wire_digest,case="r4a",*,hold_source=False):
    sys.path.insert(0,"/qualify")
    import worker as iso
    from nexus import library_knowledge_semantic_artifacts as gate
    from nexus.library_media_translation import _unique
    require(wire_digest==sha256(fixed_body(case)).hexdigest() and gate.MODEL==MODEL,
            "Unexpected fixed embedding request")
    require(not hold_source or case in SOURCE_CASES,"Invalid held source case")
    # Same exact R3d checks, redirected to stderr so stdout is only the
    # bounded supervisor protocol. No native start until all checks pass.
    with redirect_stdout(sys.stderr):
        iso.inside(False)
    env={"PATH":"/usr/bin","HOME":"/tmp/home","LC_ALL":"C","OLLAMA_MODELS":"/models",
         "OLLAMA_HOST":f"127.0.0.1:{PORT}","OLLAMA_NO_CLOUD":"1","OLLAMA_NOPRUNE":"true",
         "OLLAMA_NUM_PARALLEL":"1","OLLAMA_MAX_LOADED_MODELS":"1","OLLAMA_MAX_QUEUE":"1",
         "OLLAMA_KEEP_ALIVE":"0","GOMAXPROCS":"2","OMP_NUM_THREADS":"2",
         "CUDA_VISIBLE_DEVICES":"-1","ROCR_VISIBLE_DEVICES":"-1"}
    Path(env["HOME"]).mkdir(mode=0o700)
    proc=subprocess.Popen((str(gate.ENGINE),"serve"),cwd="/tmp",env=env,
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        start_new_session=True,close_fds=True)
    try:
        deadline=time.monotonic()+25
        while True:
            require(proc.poll() is None and time.monotonic()<deadline,"Isolated Ollama did not become ready")
            try:
                status,raw=local_http("/api/version",timeout=2,limit=4096)
                if status==200:
                    version=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique)
                    break
            except OSError:
                pass
            time.sleep(.25)
        status,raw=local_http("/api/tags",limit=64*1024)
        require(status==200,"Isolated inventory request failed")
        validate_inventory(version,json.loads(raw.decode("utf-8"),object_pairs_hook=_unique),gate.DIGEST)
        print("PASS: isolated Ollama version and exact Nomic manifest",file=sys.stderr,flush=True)
        def sent():
            print("REQUEST_SENT",flush=True)
            if case=="cancel" or hold_source:
                # Hold the sent request before reading a response. The supervisor
                # must revoke and collect the entire private sandbox.
                time.sleep(20)
                raise RuntimeError("STOP challenge was not interrupted")
        status,raw=local_http("/api/embed",body=fixed_body(case),timeout=50,
                             sent=sent,case=case)
        require(status==200,f"Fixed embedding returned HTTP {status}")
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid,signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait(timeout=5)
    # Only the fixed synthetic envelope passes through this bounded pipe;
    # raw vectors are never printed by the outer supervisor.
    print("RESULT "+wire_digest+" "+str(status)+" "+base64.b64encode(raw).decode("ascii"),flush=True)


def native_probe(decoy,bundle,group,stop,prepared,*,case="r4a",on_sent=None,on_sent_pid=None):
    if stop():
        raise InterruptedError("Synthetic embedding revoked before launch")
    import qualify_library_semantic_isolation as iso
    from qualify_library_media_translation_native import receive_batch
    require(on_sent_pid is None or (case in SOURCE_CASES and callable(on_sent_pid)
            and on_sent is None),"Unexpected crash callback")
    held=callable(on_sent) or callable(on_sent_pid)
    hold_source=case in SOURCE_CASES and held
    require((case=="cancel" or hold_source)==held,"Unexpected STOP callback")
    process=subprocess.Popen(sandbox_command(decoy,bundle,prepared.wire_sha256,case=case,hold_source=hold_source),
        cwd="/",env={"PATH":"/usr/bin","LC_ALL":"C"},stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,close_fds=True,
        pass_fds=(bundle.engine.fd,*(x.fd for x in bundle.artifacts)))
    try:
        require(Path(f"/proc/{process.pid}/cgroup").read_text().splitlines()==["0::"+iso.group_path(os.getuid())],
                "Embedding sandbox outside capped group")
        def sent():
            if stop():
                raise InterruptedError("Synthetic embedding revoked at send marker")
            iso.snapshot(group)
            if held:
                require(process.poll() is None and str(process.pid) in
                        (group/"cgroup.procs").read_text().splitlines(),"Held challenge not live")
                if on_sent_pid is not None:
                    on_sent_pid(process.pid)
                else:
                    on_sent()
        wire,status,raw=receive_batch(process,stop,time.monotonic()+90,sent)
        require(wire==prepared.wire_sha256 and not stop(),"Revoked or changed wire response")
    finally:
        try:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        finally:
            process.stdout.close()
            iso.wait_empty(group)
    iso.snapshot(group)
    return status,raw


def qualification(guardian,decoy,bundle,group):
    from nexus import library_knowledge_semantic_ollama as wire
    from nexus.guardian import Decision
    for action in ACTIONS:
        guardian.require(action)
    epoch=guardian.epoch
    def stop():
        return guardian.status()["stopped"] or guardian.epoch!=epoch or any(
            guardian.policy.evaluate(action)!=Decision.ALLOW for action in ACTIONS)
    item=fixture_item()
    prepared=wire.prepare(item)
    require(prepared.body==fixed_body(),"Fixed worker body differs from guarded wire contract")
    status,raw=native_probe(decoy,bundle,group,stop,prepared)
    candidate=wire.accept(item,raw,expected_wire_sha256=prepared.wire_sha256,status=status)
    if stop():
        raise InterruptedError("Synthetic embedding revoked before evidence")
    return dict(model=MODEL,manifest_sha256=item.request.profile.digest,
        engine_sha256=bundle.engine.sha256,dimensions=len(candidate.evidence.values),
        input_sha256=item.request.input_sha256,request_sha256=item.request.identity,
        wire_sha256=candidate.wire_sha256,envelope_sha256=candidate.envelope_sha256,
        vector_sha256=candidate.evidence.vector_sha256,prompt_tokens_claim=candidate.prompt_tokens_claim,
        review_required=True,production_qualified=False,ranking_qualified=False)


def ranking_qualification(guardian,decoy,bundle,group):
    """Fixed query/passage comparisons only; no library or production ranking."""
    from nexus import library_knowledge_semantic_ollama as wire
    from nexus import library_knowledge_semantic_rank as ranker
    from nexus.guardian import Decision
    for action in (*ACTIONS,"guardian.stop","guardian.resume"):
        guardian.require(action)
    epoch=guardian.epoch
    def stop():
        return guardian.status()["stopped"] or guardian.epoch!=epoch or any(
            guardian.policy.evaluate(action)!=Decision.ALLOW for action in ACTIONS)
    def prepare(case):
        item=fixture_item(case)
        prepared=wire.prepare(item)
        require(prepared.body==fixed_body(case),"Changed fixed ranking request")
        return item,prepared
    vectors={}
    evidence={}
    for case in RANK_CASES:
        item,prepared=prepare(case)
        status,raw=native_probe(decoy,bundle,group,stop,prepared,case=case)
        candidate=wire.accept(item,raw,expected_wire_sha256=prepared.wire_sha256,status=status)
        if stop():
            raise InterruptedError("Ranking revoked before candidate acceptance")
        _,unit,digest=ranker._checked_vector(candidate.evidence.values,DIMENSIONS)
        require(digest==candidate.evidence.vector_sha256,"Vector identity mismatch")
        vectors[case]=unit
        evidence[case]=dict(input_sha256=item.request.input_sha256,
            wire_sha256=candidate.wire_sha256,envelope_sha256=candidate.envelope_sha256,
            vector_sha256=digest)
    scores={case:fsum(a*b for a,b in zip(vectors["r4a"],vectors[case]))
            for case in RANK_CASES[1:]}
    require(min(scores["related"],scores["related2"])>scores["contrast"],
            "Fixed Portuguese ranking order failed")
    _,prepared=prepare("cancel")
    markers=[]
    def revoke():
        markers.append(True)
        guardian.set_stopped(True)
    try:
        native_probe(decoy,bundle,group,stop,prepared,case="cancel",on_sent=revoke)
    except InterruptedError:
        require(markers==[True] and guardian.status()["stopped"] and guardian.epoch!=epoch,
                "STOP not confirmed after real request marker")
    else:
        raise RuntimeError("Revoked request unexpectedly returned")
    # Exercise the actual prelaunch guard with a stale/stopped epoch, no spawn.
    def denied():
        try:
            native_probe(decoy,bundle,group,stop,prepare("r4a")[1])
        except InterruptedError:
            return
        raise RuntimeError("Revoked embedding launch unexpectedly accepted")
    denied()
    guardian.set_stopped(False)
    denied()
    require(not guardian.status()["stopped"] and guardian.epoch!=epoch,
            "Stale epoch not revoked after resume")
    print("PASS: both related passages outrank unrelated passage; sent request revoked and collected",flush=True)
    print("PASS: stopped and stale-epoch launches denied; no cancelled response accepted",flush=True)
    return dict(model=MODEL,manifest_sha256=fixture_item().request.profile.digest,
        engine_sha256=bundle.engine.sha256,dimensions=DIMENSIONS,
        cases=evidence,cosine_scores=scores,synthetic_ranking_passed=True,
        sent_request_revoked=True,review_required=True,production_qualified=False,
        ranking_qualified=False)


def service(models_dir,*,ranking_fixture=False,source_fixture=False,source_challenge=False,source_crash=False,
            data_dir=None,expected_uuid=None,system_ext4_uuid=None):
    validate_physical_args(data_dir,expected_uuid,source_challenge,source_crash)
    validate_system_args(system_ext4_uuid,data_dir,source_challenge,source_crash)
    sys.path.insert(0,str(PKG.parent))
    import qualify_library_semantic_isolation as iso
    from qualify_library_acquisition_resources import fields,singleton,delta
    from nexus import library_knowledge_semantic_artifacts as gate
    from nexus.guardian import Policy,RuntimeGuardian
    expected=iso.group_path(os.getuid())
    require(os.getuid()!=0 and Path("/proc/self/cgroup").read_text().splitlines()==["0::"+expected],
            "Expected dedicated user cgroup")
    cmd=["/usr/bin/systemctl","--user","show",iso.UNIT]
    for key in (*iso.MANAGER,"InvocationID","MainPID","ControlGroup","ActiveState"):
        cmd.extend(("-p",key))
    rec=fields(subprocess.check_output(cmd,text=True,timeout=10,env=iso.environment()),"=")
    iso.manager_check(rec,pid=os.getpid(),invocation=os.environ.get("INVOCATION_ID"),path=expected)
    group=iso.CGROOT/expected.lstrip("/")
    singleton(group,os.getpid())
    before=iso.snapshot(group)
    started=time.monotonic()
    print("PASS: exact manager/kernel caps: RAM=2GiB, CPU=100%, swap=0, tasks=64",flush=True)
    with gate.pinned_bundle(models_dir) as bundle:
        with tempfile.TemporaryDirectory(prefix="nexus-semantic-host-",dir="/tmp") as tmp:
            decoy=Path(tmp)/"private.txt"
            decoy.write_bytes(b"private synthetic decoy")
            if source_fixture or source_challenge or source_crash:
                from qualify_library_semantic_sources import qualifies,system_root
                root=system_root(system_ext4_uuid) if system_ext4_uuid is not None else (
                    data_dir if data_dir is not None else Path(tmp))
                evidence=qualifies(root,decoy,bundle,group,
                                   challenge=source_challenge,crash=source_crash,physical_uuid=expected_uuid,
                                   system_uuid=system_ext4_uuid)
                evidence.update(engine_sha256=bundle.engine.sha256,manifest_sha256=gate.DIGEST,
                                model=MODEL,dimensions=DIMENSIONS)
            else:
                allowed=(*ACTIONS,"guardian.stop","guardian.resume") if ranking_fixture else ACTIONS
                guardian=RuntimeGuardian(Path(tmp)/"guardian.sqlite",Policy(allowed=frozenset(allowed)))
                evidence=(ranking_qualification if ranking_fixture else qualification)(guardian,decoy,bundle,group)
                require(all(guardian.audit(action=a,decision="allow") for a in ACTIONS),"Fixture audit missing")
            require(decoy.read_bytes()==b"private synthetic decoy","Fixture decoy changed")
    singleton(group,os.getpid())
    metrics=delta(before,iso.snapshot(group))
    metrics["wall_seconds"]=round(time.monotonic()-started,3)
    print("SYNTHETIC SOURCE EVIDENCE:" if source_fixture or source_challenge or source_crash else
          "SYNTHETIC RANKING EVIDENCE:" if ranking_fixture else "SYNTHETIC EMBEDDING EVIDENCE:",json.dumps(evidence,sort_keys=True),flush=True)
    print("GROUP RESOURCE METRICS:",json.dumps(metrics,sort_keys=True),flush=True)
    print("PASS: exact artifacts preserved; no OOM/ceiling events or live descendants",flush=True)


def validate_physical_args(data_dir,expected_uuid,source_challenge,source_crash):
    require((data_dir is None)==(expected_uuid is None),"Explicit mount and UUID must be paired")
    require(not (source_challenge and source_crash),"Select separate crash and challenge runs")
    if data_dir is not None:
        require(source_challenge or source_crash,"Physical mode requires challenge or crash fixture")
        require(isinstance(data_dir,Path) and data_dir.is_absolute() and data_dir!=Path("/")
                and data_dir.resolve(strict=True)==data_dir
                and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",expected_uuid),
                "Canonical physical mount and exact UUID required")


def validate_system_args(system_uuid,data_dir,source_challenge,source_crash):
    if system_uuid is not None:
        require(data_dir is None and (source_challenge != source_crash)
                and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",system_uuid),
                "System ext4 fixture requires explicit UUID and separate source challenge or crash")


def launch(models_dir,*,ranking_fixture=False,source_fixture=False,source_challenge=False,source_crash=False,
            data_dir=None,expected_uuid=None,system_ext4_uuid=None):
    validate_physical_args(data_dir,expected_uuid,source_challenge,source_crash)
    validate_system_args(system_ext4_uuid,data_dir,source_challenge,source_crash)
    import qualify_library_semantic_isolation as iso
    require(os.getuid()!=0 and models_dir and models_dir.is_absolute()
            and models_dir.resolve(strict=True)==models_dir and models_dir!=Path("/")
            and not any(models_dir.is_relative_to(Path(x)) for x in ("/usr/bin","/usr/lib")),
            "Explicit canonical models directory outside runtime mounts required")
    available=re.search(r"^MemAvailable:\s+(\d+) kB$",Path("/proc/meminfo").read_text(),re.MULTILINE)
    require(available and int(available[1])*1024>=3*1024**3,"Need at least 3GiB available RAM")
    env=iso.environment()
    path=iso.CGROOT/iso.group_path(os.getuid()).lstrip("/")
    def listed():
        return bool(subprocess.check_output(["/usr/bin/systemctl","--user","list-units",
            "--all","--plain","--no-legend",iso.UNIT],env=env,text=True,timeout=5).strip())
    require(not listed() and not path.exists(),"Existing semantic qualification unit")
    cmd=["/usr/bin/systemd-run","--user","--wait","--pipe","--collect","--unit="+iso.UNIT,
         "--slice=app.slice","--service-type=exec",*("-p"+p for p in iso.PROPERTIES),
         "/usr/bin/python3",str(SCRIPT),"--service","--models-dir",str(models_dir)]
    if ranking_fixture:
        cmd.append("--ranking-fixture")
    if source_fixture:
        cmd.append("--source-fixture")
    if source_challenge:
        cmd.append("--source-challenge")
    if source_crash:
        cmd.append("--source-crash")
    if data_dir is not None:
        cmd.extend(("--data-dir",str(data_dir),"--expected-uuid",expected_uuid))
    if system_ext4_uuid is not None:
        cmd.extend(("--system-ext4-uuid",system_ext4_uuid))
    try:
        result=subprocess.run(cmd,check=False,env=env,timeout=iso.RUNTIME+30)
    finally:
        deadline=time.monotonic()+10
        while listed() or path.exists():
            require(time.monotonic()<deadline,"Semantic qualification collection unconfirmed")
            time.sleep(.2)
        print("PASS: semantic qualification unit and cgroup collected",flush=True)
    require(result.returncode==0,"Synthetic embedding qualification failed")
    print("=== V1.2.8 R6 SYSTEM EXT4 CRASH FIXTURE PASS (NOT LIBRARY VOLUME) ==="
          if system_ext4_uuid is not None and source_crash
          else "=== V1.2.8 R6 SYSTEM EXT4 STOP AND DRIFT FIXTURE PASS (NOT LIBRARY VOLUME) ==="
          if system_ext4_uuid is not None
          else "=== V1.2.8 R6 PHYSICAL EXT4 CRASH PASS ===" if data_dir is not None and source_crash
          else "=== V1.2.8 R6 PHYSICAL EXT4 STOP AND DRIFT PASS ===" if data_dir is not None
          else "=== V1.2.8 R5c NATIVE SOURCE CRASH RECOVERY PASS (NOT PHYSICAL EXT4) ==="
          if source_crash else "=== V1.2.8 R5b NATIVE SOURCE STOP AND DRIFT PASS (NOT PHYSICAL EXT4) ==="
          if source_challenge else "=== V1.2.8 R5a NATIVE CLASSIFIED SOURCE FIXTURE PASS (NOT PHYSICAL EXT4) ==="
          if source_fixture else "=== V1.2.8 R4b NATIVE SYNTHETIC RANKING AND STOP FIXTURE PASS (REVIEW REQUIRED) ==="
          if ranking_fixture else "=== V1.2.8 R4a NATIVE SYNTHETIC EMBEDDING PASS (REVIEW REQUIRED) ===")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--inside",action="store_true",help=argparse.SUPPRESS)
    mode.add_argument("--service",action="store_true",help=argparse.SUPPRESS)
    p.add_argument("--wire-sha256",help=argparse.SUPPRESS)
    p.add_argument("--models-dir",type=Path)
    p.add_argument("--data-dir",type=Path)
    p.add_argument("--expected-uuid")
    p.add_argument("--system-ext4-uuid")
    p.add_argument("--case",choices=tuple(CASES),default="r4a",help=argparse.SUPPRESS)
    fixture=p.add_mutually_exclusive_group()
    fixture.add_argument("--ranking-fixture",action="store_true")
    fixture.add_argument("--source-fixture",action="store_true")
    fixture.add_argument("--source-challenge",action="store_true")
    fixture.add_argument("--source-crash",action="store_true")
    p.add_argument("--hold-source",action="store_true",help=argparse.SUPPRESS)
    args=p.parse_args()
    require((args.inside and args.models_dir is None and args.wire_sha256 is not None)
            or (not args.inside and args.models_dir is not None and args.wire_sha256 is None),"Invalid fixture mode")
    require(not (args.inside and (args.ranking_fixture or args.source_fixture or args.source_challenge or args.source_crash)) and (args.inside or args.case=="r4a"),
            "Invalid ranking fixture mode")
    require(not args.hold_source or (args.inside and args.case in SOURCE_CASES),"Invalid held source mode")
    validate_physical_args(args.data_dir,args.expected_uuid,args.source_challenge,args.source_crash)
    validate_system_args(args.system_ext4_uuid,args.data_dir,args.source_challenge,args.source_crash)
    if args.inside:
        inside(args.wire_sha256,args.case,hold_source=args.hold_source)
    elif args.service:
        service(args.models_dir,ranking_fixture=args.ranking_fixture,source_fixture=args.source_fixture,source_challenge=args.source_challenge,source_crash=args.source_crash,
                data_dir=args.data_dir,expected_uuid=args.expected_uuid,system_ext4_uuid=args.system_ext4_uuid)
    else:
        launch(args.models_dir,ranking_fixture=args.ranking_fixture,source_fixture=args.source_fixture,source_challenge=args.source_challenge,source_crash=args.source_crash,
                data_dir=args.data_dir,expected_uuid=args.expected_uuid,system_ext4_uuid=args.system_ext4_uuid)


if __name__=="__main__":
    main()
