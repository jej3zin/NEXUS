#!/usr/bin/env python3
"""R5c: synthetic subtitle generation in a separate capped Ollama instance."""
import argparse
from contextlib import closing
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import resource
import signal
import socket
import subprocess
import sys
import tempfile
import time

SCRIPT = Path(__file__).resolve()
PKG = SCRIPT.parents[1]/"apps/backend/nexus"
UNIT = "nexus-translation-resource-qualification.service"
PYTHON = "/usr/bin/python3"
ENGINE = "/usr/bin/ollama"
MEMORY = 5*1024**3
TASKS = 96
RUNTIME = 300
CGROOT = Path("/sys/fs/cgroup")
PORT = 11434
VERSION = "0.40.25"
PROPERTIES = (f"MemoryMax={MEMORY}", "MemorySwapMax=0", "CPUQuota=100%",
              "CPUQuotaPeriodSec=100ms", f"TasksMax={TASKS}", f"RuntimeMaxSec={RUNTIME}",
              "TimeoutStopSec=5", "KillMode=control-group", "NoNewPrivileges=yes",
              "UMask=0077", "Delegate=no", "MemoryAccounting=yes", "TasksAccounting=yes")
MANAGER = {"MemoryMax": str(MEMORY), "MemorySwapMax": "0", "CPUQuotaPerSecUSec": "1s",
           "RuntimeMaxUSec": "5min", "TasksMax": str(TASKS), "TimeoutStopUSec": "5s",
           "KillMode": "control-group", "NoNewPrivileges": "yes", "Delegate": "no"}


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def environment():
    uid = os.getuid()
    return {"PATH": "/usr/bin", "LC_ALL": "C", "XDG_RUNTIME_DIR": f"/run/user/{uid}",
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}


def group_path():
    uid = os.getuid()
    return f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{UNIT}"


def snapshot(path):
    from qualify_library_acquisition_resources import Sample, counters, number
    def read(name):
        return (path/name).read_text().strip()
    require(read("cgroup.type") == "domain" and read("memory.max") == str(MEMORY)
            and read("memory.swap.max") == "0" and read("pids.max") == str(TASKS)
            and read("cpu.max") == "100000 100000" and read("cpu.max.burst") == "0",
            "Kernel resource policy mismatch")
    mem, pids, cpu = (counters(path/name) for name in ("memory.events", "pids.events", "cpu.stat"))
    require(all(mem.get(key) == 0 for key in ("max", "oom", "oom_kill"))
            and mem.get("oom_group_kill", 0) == 0 and pids.get("max") == 0,
            "Resource ceiling or OOM event")
    mc, mp, sc, tc, tp = (number(read(name)) for name in
        ("memory.current", "memory.peak", "memory.swap.current", "pids.current", "pids.peak"))
    require(0 < mc <= mp <= MEMORY and sc == 0 and 0 < tc <= tp <= TASKS,
            "Resource observations exceed caps")
    return Sample(mc, mp, sc, tc, tp, cpu["usage_usec"], cpu["throttled_usec"], cpu["nr_throttled"])


def verify_isolation():
    host = os.environ.get("NEXUS_HOST_NETNS", "")
    require(re.fullmatch(r"net:\[\d+\]", host) is not None
            and os.readlink("/proc/self/ns/net") != host
            and {name for _, name in socket.if_nameindex()} == {"lo"},
            "Expected isolated network namespace")
    decoy = os.environ.get("NEXUS_TRANSLATION_DECOY", "")
    require(decoy.startswith("/tmp/nexus-translation-host-") and not Path(decoy).exists()
            and all(not Path(path).exists() for path in
                    ("/home", "/run/user", "/sys", "/dev/dri", "/dev/nvidia0")),
            "Private path or GPU visible")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines()
                  if ":" in line)
    require(status.get("NoNewPrivs", "").strip() == "1"
            and int(status.get("CapEff", "1").strip(), 16) == 0,
            "Unexpected privileges")
    for fd in os.listdir("/proc/self/fd"):
        if int(fd) > 2:
            try:
                os.fstat(int(fd))
            except OSError:
                continue
            raise RuntimeError("Unexpected inherited descriptor")
    print("PASS: separate loopback namespace, private paths, no GPU or capabilities", flush=True)


def local_http(path, *, body=None, timeout=5, limit=128*1024):
    require((path in ("/api/version", "/api/tags") and body is None)
            or (path == "/api/generate" and type(body) is bytes),
            "Unexpected fixture endpoint")
    with closing(http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)) as conn:
        conn.request("GET" if body is None else "POST", path, body=body,
                     headers={"Accept": "application/json", "Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read(limit+1)
        require(len(raw) <= limit, "Ollama response exceeds budget")
        return response.status, raw


def run_fixture(engine_digest):
    from nexus.library_media_translation_artifacts import DIGEST
    from nexus.library_media_translation import GlossaryTerm, TranslationProfile, _unique
    from nexus import library_media_translation_ollama as ollama
    env = {"PATH": "/usr/bin", "HOME": "/tmp/home", "LC_ALL": "C",
           "OLLAMA_MODELS": "/models", "OLLAMA_HOST": f"127.0.0.1:{PORT}",
           "OLLAMA_NO_CLOUD": "1", "OLLAMA_NOPRUNE": "true",
           "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1",
           "OLLAMA_MAX_QUEUE": "1", "OLLAMA_KEEP_ALIVE": "0",
           "GOMAXPROCS": "2", "OMP_NUM_THREADS": "2",
           "CUDA_VISIBLE_DEVICES": "-1", "ROCR_VISIBLE_DEVICES": "-1"}
    Path(env["HOME"]).mkdir(mode=0o700)
    source = (b"1\n00:00:01,000 --> 00:00:05,000\nRead the book, Alice.\n\n"
              b"2\n00:00:05,000 --> 00:00:09,000\nThe train leaves at seven.\n")
    source_sha = sha256(source).hexdigest()
    kw = dict(expected_source_sha256=source_sha, source_language_claim="en",
              glossary=(GlossaryTerm("Alice", "Alice"), GlossaryTerm("book", "livro"),
                        GlossaryTerm("train", "trem"), GlossaryTerm("seven", "sete")),
              profile=TranslationProfile(engine_digest, DIGEST))
    prepared = ollama.prepare(source, **kw)
    # The instance has a private PID and network namespace, exact read-only
    # model file mounts, no GPU device; no host server or other model is used.
    proc = subprocess.Popen((ENGINE, "serve"), cwd="/tmp", env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    try:
        deadline = time.monotonic()+25
        while True:
            require(proc.poll() is None and time.monotonic() < deadline,
                    "Isolated Ollama did not become ready")
            try:
                status, raw = local_http("/api/version", timeout=2)
                if status == 200:
                    version = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
                    require(version.get("version") == VERSION, "Ollama version mismatch")
                    break
            except OSError:
                pass
            time.sleep(.25)
        status, raw = local_http("/api/tags", limit=64*1024)
        inventory = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        rows = inventory.get("models")
        require(status == 200 and type(rows) is list and len(rows) == 1
                and rows[0].get("name") == ollama.MODEL and rows[0].get("digest") == DIGEST,
                "Isolated model inventory mismatch")
        print("PASS: isolated Ollama version and one exact model manifest", flush=True)
        start = time.monotonic()
        status, raw = local_http("/api/generate", body=prepared.body, timeout=180,
                                 limit=ollama.MAX_ENVELOPE)
        result = ollama.accept(source, raw, expected_wire_sha256=prepared.wire_sha256,
                               status=status, **kw)
        candidate = result.candidate
        require(candidate.derivative.source_sha256 == source_sha
                and candidate.review_required and not result.production_qualified
                and sha256(source).hexdigest() == source_sha,
                "Unexpected translation provenance")
        print("SYNTHETIC TRANSLATION EVIDENCE:", json.dumps({
            "model": ollama.MODEL, "manifest_sha256": DIGEST, "engine_sha256": engine_digest,
            "source_sha256": source_sha, "wire_sha256": result.wire_sha256,
            "envelope_sha256": result.envelope_sha256,
            "output_sha256": candidate.derivative.output_sha256,
            "prompt_tokens_claim": result.prompt_tokens_claim,
            "output_tokens_claim": result.output_tokens_claim,
            "wall_seconds": round(time.monotonic()-start, 3),
            "review_required": True, "production_qualified": False}, sort_keys=True), flush=True)
        # Only fixed authored synthetic input and its candidate text are shown.
        for cue in candidate.review:
            print("SYNTHETIC REVIEW:", json.dumps({
                "index": cue.index, "start_ms": cue.start_ms, "end_ms": cue.end_ms,
                "original": cue.original_text, "translated": cue.translated_text,
                "flags": cue.flags}, ensure_ascii=True), flush=True)
        require(all("glossary_review" not in cue.flags and "unchanged_text" not in cue.flags
                    for cue in candidate.review), "Synthetic glossary or unchanged-text review failed")
        print("PASS: complete timed candidate, fixed glossary literal checks; semantic review pending", flush=True)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=5)


def inside(args):
    sys.path.insert(0, "/qualify")
    from nexus.library_media_translation_artifacts import TAG, manifest_relative, tag_target, descriptors
    verify_isolation()
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    manifest = Path("/models")/manifest_relative()
    tag = Path("/models")/TAG
    require(tag.is_symlink() and os.readlink(tag) == tag_target()
            and tag.resolve(strict=True) == manifest, "Unexpected isolated V2 tag")
    with manifest.open("rb") as stream:
        raw = stream.read(64*1024+1)
    layers = descriptors(raw)
    for path in (manifest, tag,
                 *(Path("/models/blobs")/("sha256-"+digest) for _, digest, _ in layers),
                 Path(ENGINE)):
        require(not os.access(path, os.W_OK), "Unexpected writable artifact")
    require(re.fullmatch(r"[a-f0-9]{64}", args.engine_sha256 or "") is not None,
            "Missing engine digest")
    run_fixture(args.engine_sha256)


def sandbox_command(decoy, engine_fd, engine_digest, artifacts):
    from nexus.library_media_translation_artifacts import TAG, manifest_relative, tag_target
    manifest_digest = artifacts[0].sha256
    require(artifacts[0].relative == manifest_relative(manifest_digest),
            "Expected exact V2 manifest blob")
    command = ["/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns",
               "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv",
               "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
               "--setenv", "LC_ALL", "C", "--setenv", "NEXUS_HOST_NETNS",
               os.readlink("/proc/self/ns/net"), "--setenv", "NEXUS_TRANSLATION_DECOY", str(decoy),
               "--ro-bind", "/usr/bin", "/usr/bin", "--ro-bind", "/usr/lib", "/usr/lib",
               "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
               "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
               "--size", str(128*1024*1024), "--tmpfs", "/tmp",
               "--dir", "/qualify", "--dir", "/qualify/nexus",
               "--dir", "/models", "--dir", "/models/blobs",
               "--dir", "/models/manifests",
               "--dir", "/models/manifests-v2", "--dir", "/models/manifests-v2/ollama.com",
               "--dir", "/models/manifests-v2/ollama.com/library",
               "--dir", "/models/manifests-v2/ollama.com/library/qwen3",
               "--ro-bind-fd", str(engine_fd), ENGINE]
    for artifact in artifacts:
        command.extend(("--ro-bind-fd", str(artifact.fd), "/models/"+artifact.relative))
    command.extend(("--symlink", tag_target(manifest_digest), "/models/"+TAG))
    for name in ("__init__.py", "library_media_subtitles.py", "library_media_translation.py",
                 "library_media_translation_ollama.py", "library_media_translation_artifacts.py"):
        command.extend(("--ro-bind", str(PKG/name), "/qualify/nexus/"+name))
    command.extend(("--ro-bind", str(SCRIPT), "/qualify/worker.py", "--remount-ro", "/",
                    "--chdir", "/tmp", "--", PYTHON, "-I", "-S", "/qualify/worker.py",
                    "--inside", "--engine-sha256", engine_digest))
    return command


def service(args):
    sys.path.insert(0, str(PKG.parent))
    from qualify_library_acquisition_resources import fields, singleton, delta
    from nexus.library_media_translation_artifacts import pinned_bundle, stamp, hash_fd, Artifact
    require(os.getuid() != 0 and Path("/proc/self/cgroup").read_text().splitlines() == ["0::"+group_path()],
            "Expected dedicated user cgroup")
    command = ["/usr/bin/systemctl", "--user", "show", UNIT]
    for key in (*MANAGER, "InvocationID", "MainPID", "ControlGroup", "ActiveState"):
        command.extend(("-p", key))
    rec = fields(subprocess.check_output(command, text=True, timeout=10, env=environment()), "=")
    invocation = os.environ.get("INVOCATION_ID", "")
    require(re.fullmatch(r"[a-f0-9]{32}", invocation) is not None
            and rec.get("InvocationID") == invocation and rec.get("MainPID") == str(os.getpid())
            and rec.get("ControlGroup") == group_path() and rec.get("ActiveState") == "active"
            and all(rec.get(key) == val for key, val in MANAGER.items()), "Manager policy mismatch")
    group = CGROOT/group_path().lstrip("/")
    singleton(group, os.getpid())
    before = snapshot(group)
    print("PASS: exact manager/kernel caps: RAM=5GiB, CPU=100%, swap=0, tasks=96", flush=True)
    started = time.monotonic()
    fd = os.open(ENGINE, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        identity = stamp(fd)
        require(0 < identity[2] <= 512*1024**2, "Engine size exceeds budget")
        digest = hash_fd(fd, identity[2])
        engine = Artifact("ollama", fd, identity, digest)
        with pinned_bundle(Path(args.models_dir)) as artifacts:
            print("PASS: exact V2 manifest, named tag and all referenced blob digests", flush=True)
            with tempfile.TemporaryDirectory(prefix="nexus-translation-host-", dir="/tmp") as tmp:
                decoy = Path(tmp)/"private.txt"
                decoy.write_bytes(b"host-only fixture")
                process = subprocess.Popen(sandbox_command(decoy, fd, digest, artifacts),
                    cwd="/", env={"PATH": "/usr/bin", "LC_ALL": "C"},
                    stdin=subprocess.DEVNULL, close_fds=True,
                    pass_fds=(fd, *(artifact.fd for artifact in artifacts)))
                try:
                    require(Path(f"/proc/{process.pid}/cgroup").read_text().splitlines() == ["0::"+group_path()],
                            "Sandbox outside capped group")
                    exit_code = process.wait(timeout=max(1, 255-(time.monotonic()-started)))
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
                require(decoy.read_bytes() == b"host-only fixture", "Host decoy modified")
        engine.verify(rehash=True)
    finally:
        os.close(fd)
    singleton(group, os.getpid())
    metrics = delta(before, snapshot(group))
    metrics["wall_seconds"] = round(time.monotonic()-started, 3)
    print("GROUP RESOURCE METRICS:", json.dumps(metrics, sort_keys=True), flush=True)
    print("PASS: model and engine unchanged, no ceiling/OOM events or remaining descendants", flush=True)
    require(exit_code == 0, "Native fixture failed; resource cleanup checked")


def launch(args):
    require(os.getuid() != 0 and args.models_dir and Path(args.models_dir).is_absolute(),
            "Run as regular user with explicit models directory")
    model_root = Path(args.models_dir)
    require(model_root.resolve(strict=True) == model_root
            and not any(model_root.is_relative_to(Path(base)) for base in ("/usr/bin", "/usr/lib")),
            "Canonical model root must be outside mounted runtime directories")
    meminfo = Path("/proc/meminfo").read_text()
    match = re.search(r"^MemAvailable:\s+(\d+) kB$", meminfo, re.MULTILINE)
    require(match and int(match[1])*1024 >= 6*1024**3, "Need at least 6GiB available RAM")
    path = CGROOT/group_path().lstrip("/")
    env = environment()
    def listed():
        return bool(subprocess.check_output(["/usr/bin/systemctl", "--user", "list-units",
            "--all", "--plain", "--no-legend", UNIT], env=env, text=True, timeout=5).strip())
    require(not listed() and not path.exists(), "Existing qualification unit")
    cmd = ["/usr/bin/systemd-run", "--user", "--wait", "--pipe", "--collect",
           "--unit="+UNIT, "--slice=app.slice", "--service-type=exec"]
    cmd.extend("-p"+prop for prop in PROPERTIES)
    cmd.extend((PYTHON, str(SCRIPT), "--service", "--models-dir", args.models_dir))
    result = subprocess.run(cmd, check=False, env=env, timeout=RUNTIME+30)
    deadline = time.monotonic()+10
    while listed() or path.exists():
        require(time.monotonic() < deadline, "Qualification cleanup unconfirmed")
        time.sleep(.2)
    print("PASS: qualification unit and cgroup collected", flush=True)
    require(result.returncode == 0, "Native translation qualification failed (unit collected)")
    print("=== R5c SYNTHETIC TRANSLATION STRUCTURE AND RESOURCES PASS (REVIEW REQUIRED) ===")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--service", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--models-dir")
    parser.add_argument("--engine-sha256", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside:
        inside(args)
    elif args.service:
        require(args.models_dir and Path(args.models_dir).is_absolute(), "Missing model directory")
        service(args)
    else:
        launch(args)


if __name__ == "__main__":
    main()
