#!/usr/bin/env python3
"""R5c: synthetic subtitle generation in a separate capped Ollama instance."""
import argparse
import base64
from contextlib import redirect_stdout
from contextlib import closing
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import resource
import selectors
import sqlite3
from uuid import uuid4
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


def local_http(path, *, body=None, timeout=5, limit=128*1024, sent=None):
    require((path in ("/api/version", "/api/tags") and body is None)
            or (path == "/api/generate" and type(body) is bytes),
            "Unexpected fixture endpoint")
    with closing(http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)) as conn:
        conn.request("GET" if body is None else "POST", path, body=body,
                     headers={"Accept": "application/json", "Content-Type": "application/json"})
        if sent is not None:
            require(path == "/api/generate", "Unexpected request observer")
            sent()
        response = conn.getresponse()
        raw = response.read(limit+1)
        require(len(raw) <= limit, "Ollama response exceeds budget")
        return response.status, raw


def fixture_inputs(engine_digest, *, multi=False, batch=None):
    from nexus.library_media_translation_artifacts import DIGEST
    from nexus.library_media_translation import GlossaryTerm, TranslationProfile
    from nexus import library_media_subtitles as subtitles
    source = (b"1\n00:00:01,000 --> 00:00:05,000\nRead the book, Alice.\n\n"
              b"2\n00:00:05,000 --> 00:00:09,000\nThe train leaves at seven.\n")
    if multi:
        cues = subtitles.parse_srt(source) + (
            subtitles.Cue(3, 9000, 13000, "Alice reads the book."),
            subtitles.Cue(4, 13000, 17000, "The train is here."),
            subtitles.Cue(5, 17000, 21000, "Seven books."),
        )
        if batch is not None:
            require(type(batch) is int and batch in (0, 1), "Unknown fixture batch")
            cues = cues[batch*4:batch*4+4]
            cues = tuple(subtitles.Cue(i, c.start_ms, c.end_ms, c.text)
                         for i, c in enumerate(cues, 1))
        source = subtitles.render_srt(cues)
    source_sha = sha256(source).hexdigest()
    kw = dict(expected_source_sha256=source_sha, source_language_claim="en",
              glossary=(GlossaryTerm("Alice", "Alice"), GlossaryTerm("book", "livro"),
                        GlossaryTerm("train", "trem"), GlossaryTerm("seven", "sete")),
              profile=TranslationProfile(engine_digest, DIGEST))
    return source, kw


def run_fixture(engine_digest, batch=None, *, sent=None):
    from nexus.library_media_translation_artifacts import DIGEST
    from nexus.library_media_translation import _unique
    from nexus import library_media_translation_ollama as ollama
    env = {"PATH": "/usr/bin", "HOME": "/tmp/home", "LC_ALL": "C",
           "OLLAMA_MODELS": "/models", "OLLAMA_HOST": f"127.0.0.1:{PORT}",
           "OLLAMA_NO_CLOUD": "1", "OLLAMA_NOPRUNE": "true",
           "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1",
           "OLLAMA_MAX_QUEUE": "1", "OLLAMA_KEEP_ALIVE": "0",
           "GOMAXPROCS": "2", "OMP_NUM_THREADS": "2",
           "CUDA_VISIBLE_DEVICES": "-1", "ROCR_VISIBLE_DEVICES": "-1"}
    Path(env["HOME"]).mkdir(mode=0o700)
    source, kw = fixture_inputs(engine_digest, multi=batch is not None, batch=batch)
    source_sha = kw["expected_source_sha256"]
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
                                 limit=ollama.MAX_ENVELOPE, **({"sent": sent} if sent is not None else {}))
        result = ollama.accept(source, raw, expected_wire_sha256=prepared.wire_sha256,
                               status=status, **kw)
        candidate = result.candidate
        require(candidate.derivative.source_sha256 == source_sha
                and candidate.review_required and not result.production_qualified
                and sha256(source).hexdigest() == source_sha,
                "Unexpected translation provenance")
        if batch is not None:
            return prepared.wire_sha256, status, raw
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
    with redirect_stdout(sys.stderr if args.batch is not None else sys.stdout):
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
    if args.batch is None:
        run_fixture(args.engine_sha256)
    else:
        # Only the bounded fixed-fixture protocol uses stdout. Diagnostics
        # remain on stderr; raw model response is never printed to terminal.
        with redirect_stdout(sys.stderr):
            wire, status, raw = run_fixture(args.engine_sha256, args.batch,
                sent=lambda: print("REQUEST_SENT", file=sys.__stdout__, flush=True))
        print("RESULT "+wire+" "+str(status)+" "+base64.b64encode(raw).decode("ascii"),
              flush=True)


def sandbox_command(decoy, engine_fd, engine_digest, artifacts, *, batch=None):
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
    if batch is not None:
        require(type(batch) is int and batch in (0, 1), "Unknown fixture batch")
        command.extend(("--batch", str(batch)))
    return command


# Bounded ASCII protocol between the trusted fixed-fixture sandbox and its
# supervisor. A marker describes an actual HTTP send, not inference completion.
MAX_FRAME = 4*((128*1024+2)//3)+256
MARKER = b"REQUEST_SENT\n"


def receive_batch(process, stop, deadline, on_sent):
    data = bytearray()
    marked = False
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            if stop() or time.monotonic() >= deadline:
                raise InterruptedError("Native translation batch interrupted")
            if not selector.select(.1):
                continue
            chunk = os.read(process.stdout.fileno(), 8192)
            if not chunk:
                break
            data.extend(chunk)
            require(len(data) <= MAX_FRAME, "Native response frame exceeded bound")
            if not marked and b"\n" in data:
                require(data.startswith(MARKER), "Unexpected native request marker")
                del data[:len(MARKER)]
                marked = True
                on_sent()
        if stop() or time.monotonic() >= deadline:
            raise InterruptedError("Native translation batch interrupted")
        require(process.wait(timeout=min(5, max(.1, deadline-time.monotonic()))) == 0,
                "Native batch process failed")
    require(marked and data.endswith(b"\n") and data.count(b"\n") == 1,
            "Incomplete native batch frame")
    parts = bytes(data[:-1]).split(b" ")
    require(len(parts) == 4 and parts[0] == b"RESULT"
            and re.fullmatch(rb"[a-f0-9]{64}", parts[1]) is not None
            and parts[2] == b"200", "Invalid native response frame")
    raw = base64.b64decode(parts[3], validate=True)
    require(0 < len(raw) <= 128*1024, "Native envelope exceeds bound")
    return parts[1].decode("ascii"), 200, raw


def wait_empty_group(group):
    from qualify_library_acquisition_resources import singleton
    deadline = time.monotonic()+5
    while True:
        try:
            singleton(group, os.getpid())
            return
        except RuntimeError:
            require(time.monotonic() < deadline, "Native batch cleanup unconfirmed")
            time.sleep(.05)


def native_batch(decoy, fd, digest, artifacts, group, batch, prepared, stop, deadline, on_sent):
    from nexus.library_media_translation_worker import Response
    if stop():
        raise InterruptedError("Native translation batch interrupted before launch")
    process = subprocess.Popen(sandbox_command(decoy, fd, digest, artifacts, batch=batch),
        cwd="/", env={"PATH": "/usr/bin", "LC_ALL": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, close_fds=True,
        pass_fds=(fd, *(artifact.fd for artifact in artifacts)))
    try:
        require(Path(f"/proc/{process.pid}/cgroup").read_text().splitlines() == ["0::"+group_path()],
                "Sandbox outside capped group")
        wire, status, raw = receive_batch(process, stop, deadline, on_sent)
        require(wire == prepared.wire_sha256, "Sandbox response not bound to exact request")
    finally:
        try:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        finally:
            process.stdout.close()
            wait_empty_group(group)
    snapshot(group)
    return Response(wire, status, raw)


def physical_target(data_dir, expected_uuid):
    """Explicit whole ext4 data mount, not root, not arbitrary subdirectory."""
    from qualify_library_torrent_job import physical_volume
    from nexus.library_volume_handle import pin_volume
    from nexus.library_acquisition_storage import _capacity
    require(type(expected_uuid) is str and re.fullmatch(r"[0-9a-fA-F-]{36}", expected_uuid),
            "Explicit expected physical volume UUID required")
    parent, uuid, mountpoint = physical_volume(data_dir)
    require(str(parent) == mountpoint and uuid == expected_uuid,
            "Physical mount or UUID mismatch")
    with pin_volume(uuid, mountpoint) as root:
        _capacity(root, 1024*1024, 64*1024*1024)
        require(os.access(parent, os.W_OK | os.X_OK), "Physical mount not writable")
    return uuid, mountpoint


def fresh_fixture_dirs(volume_fd, uuid, mountpoint, name):
    """Create only two uniquely named synthetic leaves; no existing leaf reuse."""
    from contextlib import ExitStack
    from nexus.library_media_store import Scope, _mount
    require(re.fullmatch(r"nexus-r7b-[0-9a-f]{32}", name) is not None,
            "Invalid fresh fixture identity")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    with ExitStack() as stack:
        def child(parent, component, *, fresh=False):
            try:
                os.mkdir(component, mode=0o700, dir_fd=parent)
            except FileExistsError:
                if fresh:
                    raise
            fd = os.open(component, flags, dir_fd=parent)
            stack.callback(os.close, fd)
            _mount(fd, volume_fd)
            info = os.fstat(fd)
            require(info.st_uid == os.getuid() and not info.st_mode & (0o077 if fresh else 0o022),
                    "Unsafe shared parent or nonprivate fixture directory")
            os.fsync(parent)
            return fd
        library = child(volume_fd, "Library")
        derivatives = child(library, "Derivatives")
        private = child(library, name, fresh=True)
        child(private, "Originals", fresh=True)
        child(derivatives, name, fresh=True)
    return Scope(uuid, mountpoint, f"Library/{name}/Originals",
                 f"Library/Derivatives/{name}")


def prepare_physical_fixture(data_dir, expected_uuid):
    from nexus.library_volume_handle import pin_volume
    uuid, mountpoint = physical_target(data_dir, expected_uuid)
    name = "nexus-r7b-"+uuid4().hex
    print("PHYSICAL SYNTHETIC ROOT:", str(Path(mountpoint)/"Library"/name), flush=True)
    print("PHYSICAL SYNTHETIC DERIVATIVES:", str(Path(mountpoint)/"Library"/"Derivatives"/name), flush=True)
    with pin_volume(uuid, mountpoint) as root:
        return fresh_fixture_dirs(root, uuid, mountpoint, name)


def write_physical_source(scope, source):
    from nexus.library_media_store import _parts, _write
    from nexus.library_acquisition_storage import _walk, _check_directory
    from nexus.library_volume_handle import pin_volume
    parts = _parts(scope.source_root)
    with pin_volume(scope.uuid, scope.mountpoint) as root, _walk(root, parts) as directory:
        _check_directory(root, directory, parts, scope.uuid, scope.mountpoint)
        _write(directory, "fixture.srt", source, lambda: None)
        os.fsync(directory)
    return Path(scope.mountpoint)/scope.source_root/"fixture.srt"


def reviewed_physical_handoff(guardian, db, source, original, scope, candidate, kw):
    from nexus import library_media_store as store
    from nexus import library_media_subtitles as subtitles
    from nexus import library_media_translation_review as review
    from nexus.library_inventory import InventoryEntry
    # Authored reference decisions for this synthetic fixture ONLY. They
    # are not automatically chosen from the model and not a real-media grant.
    reference = ("Leia o livro, Alice.", "O trem parte às sete.", "Alice lê o livro.",
                 "O trem está aqui.", "Sete livros.")
    decisions = tuple(subtitles.Translation(i,text) for i,text in enumerate(reference,1))
    before = original.stat()
    entry = InventoryEntry(os.fsencode(str(original.relative_to(scope.mountpoint))),
        before.st_size, before.st_mtime_ns, before.st_ino, before.st_ctime_ns)
    require(original.read_bytes() == source, "Original changed before fixture review")
    # Synthetic authored source eligibility, NOT antivirus or copyright attestation.
    eligibility = sha256(b"nexus-r7b-authored-synthetic-source-v1:"+source).hexdigest()
    plan = review.guarded_prepare_review(guardian, db, source, scope, entry, decisions,
        expected_candidate_sha256=candidate.identity, eligibility_evidence_sha256=eligibility,
        cancelled=lambda: False, **kw)
    approval_scope = plan.intent.approval_scope(scope)
    target = Path(scope.mountpoint)/scope.store_root
    require(not any(target.iterdir()), "Fresh derivative directory must be empty")
    opts = dict(expected_candidate_sha256=candidate.identity, expected_review_sha256=plan.review_sha256,
        eligibility_evidence_sha256=eligibility, cancelled=lambda: False, **kw)
    def publish(source_token, review_token):
        return review.guarded_publish_reviewed(guardian, db, source, scope, entry, decisions,
            eligibility_approval=source_token, review_approval=review_token, **opts)
    # Prove independent denial before making the synthetic fixture grants.
    token = guardian.approve(store.ELIGIBILITY, approval_scope)
    try:
        publish(token, "missing-review-approval")
    except PermissionError:
        require(not any(target.iterdir()), "Denied review staged derivative")
    else:
        raise RuntimeError("Missing review approval accepted")
    result = publish(guardian.approve(store.ELIGIBILITY, approval_scope),
                     guardian.approve(store.REVIEW_APPROVAL, approval_scope))
    inspected = store.guarded_inspect(guardian, scope, plan.intent, result.version_id,
                                      cancelled=lambda: False)
    require(inspected == result and result.review_required and not result.production_qualified,
            "Incorrect reviewed derivative receipt")
    bundle = target/result.version_id
    output = (bundle/"subtitle.srt").read_bytes()
    manifest = json.loads((bundle/"manifest.json").read_bytes())
    require(output == subtitles.derive_ptbr(source,decisions,source_language_claim="en").output
            and sha256(output).hexdigest() == result.output_sha256
            and manifest["schema"] == 2 and manifest["review_evidence_sha256"] == plan.review_sha256
            and manifest["eligibility_evidence_sha256"] == eligibility
            and original.read_bytes() == source and store._stamp(original.stat()) == store._stamp(before)
            and list(target.iterdir()) == [bundle], "Reviewed physical handoff mismatch")
    require(guardian.audit(action=store.REVIEW_APPROVAL,decision="allow")
            and guardian.audit(action=store.ELIGIBILITY,decision="allow"),
            "Independent review or eligibility audit missing")
    print("PASS: absent review denied; exact reference decisions, independent approvals and immutable sidecar", flush=True)
    print("REVIEWED SIDECAR EVIDENCE:", json.dumps({
        "machine_candidate_sha256": candidate.identity, "review_sha256": plan.review_sha256,
        "changed_indices": plan.changed_indices, "source_sha256": result.source_sha256,
        "output_sha256": result.output_sha256, "version_id": result.version_id,
        "review_required": True, "production_qualified": False}, sort_keys=True), flush=True)
    print("PASS: exact original bytes/inode/timestamps, sidecar inspection and audit", flush=True)
    return result


def run_queue_fixture(root, decoy, fd, digest, artifacts, group, *, physical_scope=None):
    from nexus.guardian import Policy, RuntimeGuardian
    from nexus import library_media_translation_progress as progress
    from nexus import library_media_translation_worker as worker
    from nexus import library_media_subtitles as subtitles
    source, kw = fixture_inputs(digest, multi=True)
    if physical_scope is None:
        original = root/"fixture.srt"
        original.write_bytes(source)
    else:
        original = write_physical_source(physical_scope, source)
        require(original.parent.parent == root, "Synthetic source root mismatch")
    from nexus.library_media_store import _stamp
    original_stamp = _stamp(original.stat())
    plan = progress.plan(source, **kw)
    require([(b.first,b.count) for b in plan.batches] == [(1,4),(5,1)],
            "Fixture must produce exactly two batches")
    for index, batch in enumerate(plan.batches):
        inner, _ = fixture_inputs(digest, multi=True, batch=index)
        require(inner == batch.source, "Host and sandbox batch mismatch")
    folder = root/"queue"
    folder.mkdir(mode=0o700)
    db_path = folder/"progress.sqlite"
    allowed = {*worker.ACTIONS, progress.CREATE, "guardian.stop", "guardian.resume"}
    approvals = set()
    if physical_scope is not None:
        from nexus import library_media_store as store
        allowed.update((store.READ, store.PUBLISH, store.INSPECT))
        approvals.update((store.ELIGIBILITY, store.REVIEW_APPROVAL))
    guardian = RuntimeGuardian(root/"guardian.sqlite", Policy(frozenset(allowed),frozenset(approvals)))
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    db = sqlite3.connect(db_path, timeout=.1)
    db_path.chmod(0o600)
    sent = []

    def execute(index, cancel=False):
        def runner(prepared, stop, deadline):
            def observed():
                sent.append(index)
                if cancel:
                    guardian.set_stopped(True)
            return native_batch(decoy, fd, digest, artifacts, group, index,
                                prepared, stop, deadline, observed)
        return worker.guarded_execute_batch(guardian, db, directory, source,
            expected_revision=index, run_fixture=runner, cancelled=lambda: False, **kw)

    try:
        progress.initialize(db)
        progress.guarded_create(guardian, db, source, cancelled=lambda: False, **kw)
        require(execute(0).completed == 1, "First native checkpoint missing")
        first = db.execute("SELECT ordinal,envelope_sha256 FROM media_translation_checkpoints").fetchall()
        require(len(first) == 1 and first[0][0] == 0, "Unexpected first checkpoint")
        print("PASS: first real batch committed after native cleanup", flush=True)
        try:
            execute(1, cancel=True)
        except InterruptedError:
            require(guardian.status()["stopped"] and sent == [0,1],
                    "Cancellation was not bound to live request")
        else:
            raise RuntimeError("Revoked native batch unexpectedly committed")
        wait_empty_group(group)
        snapshot(group)
        guardian.set_stopped(False)
        db.close()
        db = sqlite3.connect(db_path, timeout=.1)
        state, review = progress.guarded_inspect(guardian, db, source,
            cancelled=lambda: False, **kw)
        require(state.completed == 1 and review is None
                and db.execute("SELECT ordinal,envelope_sha256 FROM media_translation_checkpoints").fetchall() == first,
                "Interrupted batch was committed or prior checkpoint changed")
        print("PASS: Guardian STOP after request send; no checkpoint; DB reopened", flush=True)
        require(execute(1).completed == 2 and sent == [0,1,1],
                "Exact missing batch resume failed")
        state, review = progress.guarded_inspect(guardian, db, source,
            cancelled=lambda: False, **kw)
        require(state.completed == state.total == 2 and state.review_required
                and not state.production_qualified and review is not None,
                "Incomplete review candidate")
        require(original.read_bytes() == source and _stamp(original.stat()) == original_stamp
                and review.derivative.source_sha256 == sha256(source).hexdigest()
                and [(c.index,c.start_ms,c.end_ms) for c in subtitles.parse_srt(source)]
                == [(c.index,c.start_ms,c.end_ms) for c in subtitles.parse_srt(review.derivative.output)],
                "Original identity or cue timing changed")
        require(all("glossary_review" not in c.flags and "unchanged_text" not in c.flags
                    for c in review.cues), "Synthetic glossary or unchanged-text review failed")
        for cue in review.cues:
            print("SYNTHETIC REVIEW:", json.dumps({
                "index": cue.index, "start_ms": cue.start_ms, "end_ms": cue.end_ms,
                "original": cue.original_text, "translated": cue.translated_text,
                "flags": cue.flags}, ensure_ascii=True), flush=True)
        print("PASS: resumed only missing batch; original and exact timing preserved", flush=True)
        receipts = db.execute("SELECT ordinal,envelope_sha256 FROM media_translation_checkpoints ORDER BY ordinal").fetchall()
        require(len(receipts) == 2 and receipts[:1] == first and receipts[1][0] == 1
                and guardian.audit(action=worker.RUN) and guardian.audit(action="guardian.stop")
                and guardian.audit(action="guardian.resume"), "Missing exact checkpoint or Guardian audit")
        print("QUEUE EVIDENCE:", json.dumps({"source_sha256": sha256(source).hexdigest(),
            "plan_sha256": plan.identity, "wire_sha256": [b.wire_sha256 for b in plan.batches],
            "envelope_sha256": [row[1] for row in receipts], "engine_sha256": digest,
            "manifest_sha256": kw["profile"].model_sha256_claim,
            "output_sha256": review.derivative.output_sha256,
            "review_required": True, "production_qualified": False},sort_keys=True), flush=True)
        if physical_scope is not None:
            reviewed_physical_handoff(guardian, db, source, original, physical_scope, review, kw)
            require(_stamp(original.stat()) == original_stamp and original.read_bytes() == source,
                    "Physical original changed across complete fixture")
    finally:
        db.close()
        os.close(directory)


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
    failure = None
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
                if args.queue_fixture:
                    try:
                        if args.data_dir:
                            scope = prepare_physical_fixture(args.data_dir, args.expected_uuid)
                            root = (Path(scope.mountpoint)/scope.source_root).parent
                            run_queue_fixture(root, decoy, fd, digest, artifacts, group, physical_scope=scope)
                            require(physical_target(args.data_dir,args.expected_uuid)
                                    == (scope.uuid,scope.mountpoint), "Physical volume changed")
                            print("PASS: physical synthetic evidence retained in new private directories", flush=True)
                        else:
                            run_queue_fixture(Path(tmp), decoy, fd, digest, artifacts, group)
                        exit_code = 0
                    except Exception as exc:
                        failure = exc
                        exit_code = 1
                else:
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
    if failure is not None:
        raise failure
    require(exit_code == 0, "Native fixture failed; resource cleanup checked")


def launch(args):
    require(os.getuid() != 0 and args.models_dir and Path(args.models_dir).is_absolute(),
            "Run as regular user with explicit models directory")
    model_root = Path(args.models_dir)
    require(model_root.resolve(strict=True) == model_root
            and not any(model_root.is_relative_to(Path(base)) for base in ("/usr/bin", "/usr/lib")),
            "Canonical model root must be outside mounted runtime directories")
    if args.data_dir:
        sys.path.insert(0,str(PKG.parent))
        physical_target(args.data_dir,args.expected_uuid)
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
    if args.queue_fixture:
        cmd.append("--queue-fixture")
    if args.data_dir:
        cmd.extend(("--data-dir",args.data_dir,"--expected-uuid",args.expected_uuid))
    result = subprocess.run(cmd, check=False, env=env, timeout=RUNTIME+30)
    deadline = time.monotonic()+10
    while listed() or path.exists():
        require(time.monotonic() < deadline, "Qualification cleanup unconfirmed")
        time.sleep(.2)
    print("PASS: qualification unit and cgroup collected", flush=True)
    require(result.returncode == 0, "Native translation qualification failed (unit collected)")
    if args.data_dir:
        require(physical_target(args.data_dir,args.expected_uuid) == (args.expected_uuid,args.data_dir),
                "Physical volume changed after unit collection")
        print("=== V1.2.6 R7b PHYSICAL EXT4 REVIEWED FIXTURE PASS ===")
    else:
        print("=== V1.2.6 R6c NATIVE QUEUE FIXTURE PASS (REVIEW REQUIRED) ===" if args.queue_fixture
              else "=== R5c SYNTHETIC TRANSLATION STRUCTURE AND RESOURCES PASS (REVIEW REQUIRED) ===")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--service", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--models-dir")
    parser.add_argument("--queue-fixture", action="store_true")
    parser.add_argument("--data-dir", help="Explicit consented physical ext4 mount for reviewed synthetic fixture")
    parser.add_argument("--expected-uuid")
    parser.add_argument("--batch", type=int, choices=(0,1), help=argparse.SUPPRESS)
    parser.add_argument("--engine-sha256", help=argparse.SUPPRESS)
    args = parser.parse_args()
    require(bool(args.data_dir) == bool(args.expected_uuid)
            and (not args.data_dir or (args.queue_fixture and not args.inside)),
            "Physical test requires queue mode, mount and expected UUID")
    require(args.batch is None or args.inside, "Batch mode is sandbox-only")
    require(not args.queue_fixture or not args.inside, "Queue supervisor is host-only")
    if args.inside:
        inside(args)
    elif args.service:
        require(args.models_dir and Path(args.models_dir).is_absolute(), "Missing model directory")
        service(args)
    else:
        launch(args)


if __name__ == "__main__":
    main()
