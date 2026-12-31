#!/usr/bin/env python3
"""Persistent-profile endurance pilot, 8h pretest and comparable 24h/72h runs; not release certification."""
import argparse
import errno
import hashlib
import json
import math
import os
import re
from pathlib import Path
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
from threading import Thread
import time
from contextlib import closing

import httpx

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "apps/backend"
MODEL = "qwen2.5:3b"
DIGEST = "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b"
EMBED = "nomic-embed-text:latest"
EMBED_DIGEST = "0a109f422b47e3a30ba2b10eca18548e944e8a23073ee3f3e947efcf3c45e59f"
MIB = 1024 ** 2
ROUNDS = 3
PAUSE = 30
ROUND_TIMEOUT = 180
SAMPLE_INTERVAL = 5
PRETEST_SECONDS = 8 * 3600
MAX_SAMPLE_GAP = 30
MAX_SUSPEND_GAP = 2
MIN_PRETEST_ROUNDS = 120
DAY_SECONDS = 24 * 3600
MIN_DAY_ROUNDS = 3 * MIN_PRETEST_ROUNDS
SOAK_SECONDS = 72 * 3600
MIN_SOAK_ROUNDS = 9 * MIN_PRETEST_ROUNDS

# Keep every continuous diagnostic byte within an explicit run budget.
# Each segment stays well below the systemd 128 MiB per-file limit.
LOG_SEGMENT_BYTES = 32 * MIB
CONTINUOUS_LOG_BUDGETS = {"ollama": 2048 * MIB, "launcher": 256 * MIB}


def write_segments(source, root, label, *, segment_bytes, total_bytes):
    """Drain binary output into exclusive, private segments, never truncate.

    Exceeding the total budget is a failed run, not silent evidence loss.
    The first segment keeps the existing <label>.log name.
    """
    require(label in CONTINUOUS_LOG_BUDGETS, "Unknown continuous log")
    require(type(segment_bytes) is int and 0 < segment_bytes <= LOG_SEGMENT_BYTES
            and type(total_bytes) is int and segment_bytes <= total_bytes
            <= CONTINUOUS_LOG_BUDGETS[label], "Invalid continuous log budget")
    count = index = offset = 0

    def open_segment(number):
        name = label + (f".{number:04d}" if number else "") + ".log"
        fd = os.open(root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        return os.fdopen(fd, "wb")

    out = open_segment(index)
    try:
        while chunk := source.read(65536):
            view = memoryview(chunk)
            while view:
                require(count < total_bytes, label + " log budget exceeded")
                if offset == segment_bytes:
                    out.close()
                    index += 1
                    out = open_segment(index)
                    offset = 0
                length = min(len(view), segment_bytes-offset, total_bytes-count)
                out.write(view[:length])
                offset += length
                count += length
                view = view[length:]
    finally:
        out.close()
    return count


class LogPump:
    """Bounded diagnostic drain; never use it for structured runner evidence."""
    def __init__(self, source, root, label):
        self.error = None

        def drain():
            try:
                with source:
                    write_segments(source, root, label, segment_bytes=LOG_SEGMENT_BYTES,
                                   total_bytes=CONTINUOUS_LOG_BUDGETS[label])
            except Exception as exc:
                self.error = exc

        self.thread = Thread(target=drain, name="g6-log-"+label, daemon=True)
        try:
            self.thread.start()
        except BaseException:
            source.close()
            raise

    def check(self):
        if self.error is not None:
            raise RuntimeError("Continuous G6 log failed") from self.error

    def finish(self):
        self.thread.join(timeout=10)
        require(not self.thread.is_alive(), "Continuous G6 log drain did not finish")
        self.check()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def emit(event, **values):
    print(json.dumps({"event": event, "time": time.time(), **values}), flush=True)


def command(*args):
    return subprocess.check_output(args, text=True, timeout=10).strip()


def verify_head(expected):
    require(command("git", "-C", str(REPO), "rev-parse", "HEAD") == expected,
            "Candidate SHA mismatch")
    require(not command("git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=no"),
            "Tracked worktree is modified")


def verify_candidate(expected, release_digest=None):
    """Git checkout or previously staged, externally approved package.

    The trusted caller must verify the release before executing this script.
    This check is defense in depth, not a grant issuer.
    """
    if release_digest is None:
        verify_head(expected)
        return
    require(re.fullmatch(r"[0-9a-f]{40}", expected) is not None, "Invalid release SHA")
    require(re.fullmatch(r"[0-9a-f]{64}", release_digest) is not None, "Invalid release digest")
    require(Path(sys.executable).resolve(strict=True) ==
            REPO / "runtime/python/bin/python3.12", "Packaged interpreter required")
    sys.path.insert(0, str(BACKEND))
    from nexus.startup_integrity import verify_release
    try:
        verify_release(REPO, release_digest)
    finally:
        sys.path.pop(0)
    require((REPO / "approved-release").read_bytes() == (expected + "\n").encode("ascii"),
            "Approved release SHA mismatch")


def verify_network():
    links = json.loads(command("ip", "-j", "link", "show"))
    require(len(links) == 1 and links[0]["ifname"] == "lo" and "UP" in links[0]["flags"],
            "Requires a loopback-only namespace")
    for family, address, ip_flag in (
        (socket.AF_INET, ("192.0.2.1", 443), "-4"),
        (socket.AF_INET6, ("2001:db8::1", 443), "-6"),
    ):
        require(not command("ip", ip_flag, "route", "show", "default"), "Default route present")
        with socket.socket(family) as sock:
            sock.settimeout(2)
            require(sock.connect_ex(address) in (errno.ENETUNREACH, errno.EHOSTUNREACH),
                    "External route probe not blocked")


def parse_gpu_rows(rows):
    """Accept fractional NVIDIA telemetry without rounding safety thresholds."""
    require(bool(rows), "GPU telemetry unavailable")
    gpu = []
    for row in rows:
        fields = row.split(",")
        require(len(fields) == 4, "Invalid GPU telemetry")
        try:
            values = [float(field.strip()) for field in fields]
        except ValueError as exc:
            raise RuntimeError("Invalid GPU telemetry") from exc
        require(all(math.isfinite(value) for value in values), "Invalid GPU telemetry")
        temperature, used, total, utilization = values
        require(0 <= temperature <= 150 and 0 <= used <= total
                and total > 0 and 0 <= utilization <= 100, "Invalid GPU telemetry")
        gpu.append(values)
    return gpu


def resources(root):
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, value = line.partition(":")
        if key in ("MemAvailable", "SwapTotal", "SwapFree"):
            memory[key] = int(value.split()[0]) // 1024
    swap = memory["SwapTotal"] - memory["SwapFree"]
    fs = os.statvfs(root)
    tmp = os.statvfs("/tmp")
    rows = command("nvidia-smi", "--query-gpu=temperature.gpu,memory.used,memory.total,utilization.gpu",
                   "--format=csv,noheader,nounits").splitlines()
    gpu = parse_gpu_rows(rows)
    cpu_temps = []
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (hw / "name").read_text().strip() in ("coretemp", "k10temp"):
                cpu_temps.extend(int(p.read_text()) / 1000 for p in hw.glob("temp*_input"))
        except OSError:
            continue
    return {"ram_available_mib": memory["MemAvailable"], "swap_used_mib": swap,
            "disk_free_mib": fs.f_bavail * fs.f_frsize // MIB, "disk_inodes": fs.f_favail,
            "tmp_free_mib": tmp.f_bavail * tmp.f_frsize // MIB,
            "gpu": gpu, "cpu_temp_c": max(cpu_temps) if cpu_temps else None}


MIN_FREE_MIB = 10240


def endurance_preflight(store, sample):
    """Read only the two pinned local manifests. Never replace approved identities."""
    issues = []
    deficit = max(0, MIN_FREE_MIB - sample["disk_free_mib"])
    if deficit:
        issues.append(f"SSD reserve breached: missing {deficit} MiB")
    if sample["disk_inodes"] < 1000:
        issues.append("SSD inode reserve breached")
    for name, expected in ((MODEL, DIGEST), (EMBED, EMBED_DIGEST)):
        model, tag = name.split(":")
        path = store / "manifests" / "registry.ollama.ai" / "library" / model / tag
        try:
            if path.resolve(strict=True) != path or not path.is_file():
                raise ValueError
            with path.open("rb") as stream:
                raw = stream.read(1048577)
            if len(raw) > 1048576:
                raise ValueError
            actual = hashlib.sha256(raw).hexdigest()
        except (OSError, RuntimeError, ValueError):
            issues.append(f"{name}: local manifest unavailable or invalid")
            continue
        if actual != expected:
            issues.append(f"{name}: expected {expected}, observed {actual}")
    return issues


def enforce(sample, initial_swap):
    require(sample["ram_available_mib"] >= 2048, "RAM reserve breached")
    require(0 <= sample["swap_used_mib"] <= min(8192, initial_swap + 2048),
            "Swap limit breached")
    require(sample["disk_free_mib"] >= MIN_FREE_MIB and sample["disk_inodes"] >= 1000,
            "SSD reserve breached")
    require(sample["tmp_free_mib"] >= 512, "System tmp reserve breached")
    require(all(row[0] < 85 for row in sample["gpu"]), "GPU temperature limit breached")
    require(sample["cpu_temp_c"] is None or sample["cpu_temp_c"] < 95,
            "CPU temperature limit breached")


def group_alive(pid):
    try:
        os.killpg(pid, 0)
        return True
    except ProcessLookupError:
        return False


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            pass
    if group_alive(process.pid):
        os.killpg(process.pid, signal.SIGTERM)
        deadline = time.monotonic() + 3
        while group_alive(process.pid) and time.monotonic() < deadline:
            time.sleep(0.1)
        if group_alive(process.pid):
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)
    deadline = time.monotonic() + 5
    while group_alive(process.pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    require(not group_alive(process.pid), "Residual process group")


def client(port, token=None, timeout=5):
    return httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False,
                        follow_redirects=False, timeout=timeout,
                        headers={"Authorization": "Bearer " + token} if token else {})


def profile_data(root):
    return root / "data/nexus-profiles/endurance/data/nexus/foundation"


def checked_response(response):
    response.raise_for_status()
    return response.json()


def workload(root, round_number):
    verify_network()
    sys.path.insert(0, str(BACKEND))
    from nexus.model_router_benchmark import benchmark

    token = (profile_data(root) / "api-token").read_text().strip()
    with client(8765, token, timeout=170) as c:
        def post(path, body, routed=False):
            return checked_response(c.post(path, json=body,
                params={"provider": "ollama"} if routed else None))

        def step(label, fn):
            started = time.monotonic()
            result = fn()
            emit("step", round=round_number, label=label, seconds=round(time.monotonic()-started, 3))
            return result

        if round_number == 1:
            for name, digest, tasks, context, ram, quant in (
                (MODEL, DIGEST, ["chat", "planning"], 4096, 4096, "Q4_K_M"),
                (EMBED, EMBED_DIGEST, ["embedding"], 2048, 1024, "F16"),
            ):
                post("/api/v1/model-router/profiles", {"profile": {
                    "name": name, "digest": digest, "tasks": tasks, "context_tokens": context,
                    "quantization": quant, "device": "cpu", "ram_mib": ram,
                    "vram_mib": 0, "quality": 3, "latency": 3},
                    "expected_revision": 0, "confirmed": True}, True)
            post("/api/v1/memories", {"content": "NEXUS funciona offline por padrão."})

        selected = step("selection", lambda: post("/api/v1/model-router/preview",
            {"task": "planning", "context_tokens": 4096, "preference": "balanced"}, True))
        require((selected.get("selected") or {}).get("identity") == MODEL+"@"+DIGEST,
                "Wrong planning identity")

        def agent():
            task = post("/api/v1/agents/tasks", {"agent": "planner",
                "goal": "Use memory_search para consultar NEXUS. Depois proponha um plano curto de testes locais."})
            result = post("/api/v1/agents/tasks/"+task["id"]+"/plan",
                          {"model": None, "provider": "ollama", "confirmed": True})
            require(result.get("state") == "completed" and str(result.get("result") or "").strip(),
                    "Agent incomplete")
        step("agent", agent)

        def planner():
            before = checked_response(c.get("/api/v1/projects"))
            result = post("/api/v1/projects/preview", {"objective": "Criar um plano simples para revisar a documentação local.",
                "model": None, "provider": "ollama", "confirmed": True})
            require(bool(result.get("tasks")) and isinstance(result.get("plan"), dict),
                    "Planner incomplete")
            require(before == checked_response(c.get("/api/v1/projects")), "Unexpected project persistence")
        step("planner", planner)

        def chat():
            response = c.post("/api/v1/chat", json={"model": MODEL, "message": "Quanto é 2 + 2?",
                "routing": {"provider": "ollama", "digest": DIGEST, "task": "chat",
                            "context_tokens": 4096, "preference": "balanced"}})
            response.raise_for_status()
            frames = [json.loads(line) for line in response.text.splitlines() if line]
            require(bool(frames) and frames[-1].get("done") is True
                    and not any(x.get("error") for x in frames)
                    and bool("".join(x.get("content", "") for x in frames).strip()), "Chat incomplete")
        step("chat", chat)

        text = "NEXUS funciona offline por padrão."
        embedding = step("embedding", lambda: post("/api/v1/model-router/embed",
            {"name": EMBED, "digest": EMBED_DIGEST, "text": text, "context_tokens": 2048,
             "expected_dimensions": 768, "confirmed": True}, True))
        require(len(embedding.get("embedding", [])) == 768, "Embedding dimension mismatch")

        def memory():
            opts = {"model": EMBED, "digest": EMBED_DIGEST, "provider": "ollama",
                    "context_tokens": 2048, "confirmed": True}
            index = post("/api/v1/advanced-memory/index/rebuild", opts)
            result = post("/api/v1/advanced-memory/hybrid", {**opts, "query": text, "limit": 10})
            require(index.get("indexed") == 1 and index.get("space") == result.get("space")
                    and any(x.get("content") == text and x.get("semantic_similarity") is not None
                            for x in result["items"]), "Memory retrieval mismatch")
        step("memory", memory)

        cases = [{"prompt": "Responda somente com o número: 2+2.", "expected": "4"},
                 {"prompt": "Responda somente com o número: 10*5.", "expected": "50"},
                 {"prompt": "Responda somente com a palavra NEXUS.", "expected": "NEXUS"}]
        report = step("benchmark", lambda: benchmark(c, "ollama", cases, MODEL, DIGEST, 4096, 512))
        require(report["exact_match_rate"] == 1, "Benchmark quality gate failed")
        emit("benchmark", round=round_number, median_ms=report["median_inference_ms"], exact=3)

        body = {"name": MODEL, "digest": DIGEST, "prompt": "Teste de segurança",
                "context_tokens": 4096, "output_tokens": 32, "confirmed": False}
        path = "/api/v1/model-router/generate"
        require(c.post(path, json=body, params={"provider": "ollama"}).status_code == 403,
                "Unconfirmed generation not blocked")
        require(c.post(path, json={**body, "confirmed": True, "digest": "0"*64},
                       params={"provider": "ollama"}).status_code == 503, "Wrong digest not blocked")
    emit("round_workload_pass", round=round_number)


def clock_sample():
    return time.monotonic(), time.clock_gettime(time.CLOCK_BOOTTIME)


def check_clock(previous, current):
    active = current[0] - previous[0]
    boot = current[1] - previous[1]
    require(0 <= active <= MAX_SAMPLE_GAP, "Monitoring gap exceeded")
    require(abs(boot - active) <= MAX_SUSPEND_GAP, "Suspend or clock discontinuity detected")


def continue_rounds(number, elapsed, duration):
    return elapsed < duration if duration else number < ROUNDS


def run_spec(pretest=False, soak=False, day=False):
    require(sum((pretest, soak, day)) <= 1, "Choose one endurance mode")
    if day:
        return DAY_SECONDS, MIN_DAY_ROUNDS, "ENDURANCE_24H_PASS"
    if soak:
        return SOAK_SECONDS, MIN_SOAK_ROUNDS, "ENDURANCE_SOAK_72H_PASS"
    if pretest:
        return PRETEST_SECONDS, MIN_PRETEST_ROUNDS, "ENDURANCE_PRETEST_8H_PASS"
    return 0, ROUNDS, "ENDURANCE_PILOT_PASS"


def require_completion(elapsed, rounds, duration, minimum):
    require(elapsed >= duration and rounds >= minimum,
            "Endurance duration or workload count insufficient")


def process_identity(pid):
    # /proc stat field 22, after the parenthesized comm field.
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(pid), int(fields[19]))


def stable_children(previous, current):
    require(len(current) == 2 and len(set(current)) == 2, "Expected two distinct children")
    current = tuple(sorted(current))
    require(previous is None or previous == current, "Backend or desktop process replaced")
    return current


def update_range(summary, key, value):
    if value is None:
        return
    if key not in summary:
        summary[key] = {"min": value, "max": value, "last": value}
    else:
        row = summary[key]
        row["min"] = min(row["min"], value)
        row["max"] = max(row["max"], value)
        row["last"] = value


def process_growth(warm, latest):
    require(warm.keys() == latest.keys(), "Process metrics identity mismatch")
    return [{"pid": pid, "rss_delta_kib": latest[pid]["rss_kib"] - warm[pid]["rss_kib"],
             "fds_delta": latest[pid]["fds"] - warm[pid]["fds"]}
            for pid in sorted(warm)]


def cpu_ticks():
    fields = Path("/proc/stat").read_text().splitlines()[0].split()
    require(fields[0] == "cpu" and len(fields) >= 9, "CPU telemetry unavailable")
    ticks = list(map(int, fields[1:9]))
    return sum(ticks), ticks[3] + ticks[4]


def cpu_percent(previous, current):
    total = current[0] - previous[0]
    idle = current[1] - previous[1]
    require(total > 0 and 0 <= idle <= total, "Invalid CPU counters")
    return round(100 * (total - idle) / total, 2)


def worker_evidence(path, number):
    require(path.stat().st_size <= 1048576, "Worker log too large")
    events = []
    for line in path.read_text().splitlines():
        if line.startswith('{"event":'):
            event = json.loads(line)
            require(event.get("round") == number, "Worker evidence round mismatch")
            events.append(event)
    steps = [event["label"] for event in events if event["event"] == "step"]
    require(steps == ["selection", "agent", "planner", "chat", "embedding", "memory", "benchmark"],
            "Missing workload step evidence")
    reports = [event for event in events if event["event"] == "benchmark"]
    require(len(reports) == 1 and reports[0].get("exact") == 3, "Missing benchmark evidence")
    require(events[-1]["event"] == "round_workload_pass", "Missing worker completion evidence")
    for event in events:
        if event["event"] in ("step", "benchmark"):
            value = event["seconds"] if event["event"] == "step" else event["median_ms"]
            require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
                    "Invalid workload metric")
    return events


def launcher_environment(env, *, packaged):
    """Keep packaged software rendering scoped to the desktop/backend pair.

    The Ollama server keeps its own environment. Use fixed reviewed values
    rather than inheriting arbitrary host graphics overrides.
    """
    result = dict(env)
    if packaged:
        result.update(
            GDK_BACKEND="x11",
            __EGL_VENDOR_LIBRARY_FILENAMES="/usr/share/glvnd/egl_vendor.d/50_mesa.json",
            __GLX_VENDOR_LIBRARY_NAME="mesa",
            LIBGL_ALWAYS_SOFTWARE="1",
            GALLIUM_DRIVER="llvmpipe",
            LP_NUM_THREADS="2",
        )
    return result


def ollama_environment(env, *, managed_cuda):
    """Scope the reviewed CUDA loader path to the isolated Ollama process only."""
    result = dict(env)
    if managed_cuda:
        result["LD_LIBRARY_PATH"] = "/usr/lib/ollama:/opt/cuda/lib64"
    return result


def report_due(root, written, *, commit, duration, elapsed, rounds, samples,
               ranges, growth, final=False):
    """Publish cumulative validated observations once per milestone."""
    if not duration:
        return
    require(duration in (PRETEST_SECONDS, DAY_SECONDS, SOAK_SECONDS), "Unknown duration")
    require(re.fullmatch(r"[a-f0-9]{40}", commit) is not None, "Invalid report commit")
    require(math.isfinite(elapsed) and elapsed >= 0 and rounds > 0 and samples > 0,
            "Invalid report counters")
    for hours, minimum in ((8, MIN_PRETEST_ROUNDS), (24, MIN_DAY_ROUNDS), (72, MIN_SOAK_ROUNDS)):
        threshold = hours * 3600
        if threshold > duration or hours in written or elapsed < threshold:
            continue
        terminal = threshold == duration
        if terminal and not final:
            continue
        if terminal:
            require_completion(elapsed, rounds, duration, minimum)
        report = {
            "version": 1, "commit": commit, "milestone_hours": hours,
            "target_hours": duration // 3600, "elapsed_seconds": elapsed,
            "status": "completed" if terminal else "intermediate",
            "rounds": rounds, "samples": samples, "minimum_rounds": minimum,
            "workload_met": rounds >= minimum, "ranges": ranges,
            "process_growth": growth, "benchmark_exact_matches": rounds * 3,
            "final_integrity_checked": terminal, "homologated": False,
            "models": {MODEL: DIGEST, EMBED: EMBED_DIGEST},
        }
        name = f"endurance-{hours}h.json"
        raw = json.dumps(report, sort_keys=True, allow_nan=False) + "\n"
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root,
                                         delete=False) as tmp:
            stage = Path(tmp.name)
            try:
                tmp.write(raw)
                tmp.flush()
                os.fsync(tmp.fileno())
                os.link(stage, root / name)
            finally:
                stage.unlink(missing_ok=True)
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        written.add(hours)
        emit("endurance_report", file=name, milestone_hours=hours, status=report["status"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expected-commit", required=True)
    p.add_argument("--model-store", type=Path, required=True)
    p.add_argument("--release-digest", help="Externally approved staged release digest; otherwise verify Git checkout")
    p.add_argument("--confirm", action="store_true", required=True)
    p.add_argument("--preflight-only", action="store_true",
                   help="Check private manifests and resource reserves without launching services")
    p.add_argument("--managed-cuda", action="store_true",
                   help="Use the fixed CUDA 13 runtime of the managed sandbox")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--pretest-8h", action="store_true", help="Explicit eight-hour monitored pretest")
    modes.add_argument("--soak-24h", action="store_true", help="Explicit monitored 24-hour run")
    modes.add_argument("--soak-72h", action="store_true", help="Comparable 72-hour monitored soak")
    args = p.parse_args()
    duration, minimum, pass_event = run_spec(args.pretest_8h, args.soak_72h, args.soak_24h)
    os.umask(0o077)
    verify_candidate(args.expected_commit, args.release_digest)
    verify_network()
    if args.managed_cuda:
        require(args.release_digest is not None and REPO == Path("/release")
                and args.model_store == Path("/models"),
                "Managed CUDA requires fixed packaged sandbox")
    store = args.model_store.resolve(strict=True)
    require(store.is_dir() and store.stat().st_uid == os.getuid()
            and store.stat().st_mode & 0o077 == 0
            and store != Path("/var/lib/ollama"), "Use a private verified model copy")
    if args.preflight_only:
        sample = resources(Path(tempfile.gettempdir()))
        issues = endurance_preflight(store, sample)
        emit("preflight", issues=issues, disk_free_mib=sample["disk_free_mib"],
             required_mib=MIN_FREE_MIB)
        require(not issues, "Endurance prerequisites not met")
        enforce(sample, sample["swap_used_mib"])
        return
    require(bool(os.environ.get("DISPLAY")) and bool(os.environ.get("XAUTHORITY")),
            "Run under xvfb-run -a")
    root = Path(tempfile.mkdtemp(prefix="nexus-endurance-pilot-")).resolve()
    emit("root", path=str(root), commit=args.expected_commit,
         duration_seconds=duration, minimum_rounds=minimum, rounds=None if duration else ROUNDS)
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "DISPLAY", "XAUTHORITY")
           if key in os.environ}
    for key, name in (("HOME", "home"), ("XDG_DATA_HOME", "data"), ("XDG_CONFIG_HOME", "config"),
                      ("XDG_STATE_HOME", "state"), ("XDG_CACHE_HOME", "cache"),
                      ("XDG_RUNTIME_DIR", "runtime"), ("TMPDIR", "tmp")):
        path = root / name
        path.mkdir(mode=0o700)
        env[key] = str(path)
    env.update(OLLAMA_HOST="127.0.0.1:11434", OLLAMA_MODELS=str(store),
               OLLAMA_NO_CLOUD="1", OLLAMA_CONTEXT_LENGTH="4096",
               OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_NUM_PARALLEL="1",
               TMP=env["TMPDIR"], TEMP=env["TMPDIR"])
    initial = resources(root)
    issues = endurance_preflight(store, initial)
    if issues:
        emit("preflight", issues=issues, disk_free_mib=initial["disk_free_mib"],
             required_mib=MIN_FREE_MIB)
    enforce(initial, initial["swap_used_mib"])
    emit("baseline", **initial)
    processes = []
    log_pumps = []
    last_clock = None
    last_cpu = cpu_ticks()
    child_identity = None
    warm_processes = None
    latest_processes = {}
    ranges = {}
    samples = 0
    last_summary_hour = 0
    written = set()

    def reports(elapsed, *, final=False):
        report_due(root, written, commit=args.expected_commit, duration=duration,
                   elapsed=elapsed, rounds=number, samples=samples, ranges=ranges,
                   growth=process_growth(warm_processes, latest_processes), final=final)

    def launch(label, argv, cwd=REPO, *, environment=None):
        options = dict(cwd=cwd, env=env if environment is None else environment,
                       stderr=subprocess.STDOUT, start_new_session=True)
        if label in CONTINUOUS_LOG_BUDGETS:
            proc = subprocess.Popen(argv, stdout=subprocess.PIPE, bufsize=0, **options)
            processes.append(proc)
            log_pumps.append(LogPump(proc.stdout, root, label))
        else:
            # Per-round evidence must remain complete and unsegmented.
            with (root / (label + ".log")).open("xb") as out:
                proc = subprocess.Popen(argv, stdout=out, **options)
            processes.append(proc)
        return proc

    def monitor():
        nonlocal last_clock, last_cpu, child_identity, latest_processes, samples
        for pump in log_pumps:
            pump.check()
            require(pump.thread.is_alive(), "Continuous G6 log closed unexpectedly")
        current = clock_sample()
        if last_clock is not None:
            check_clock(last_clock, current)
        last_clock = current
        sample = resources(root)
        current_cpu = cpu_ticks()
        if current_cpu[0] > last_cpu[0]:
            sample["cpu_percent"] = cpu_percent(last_cpu, current_cpu)
        last_cpu = current_cpu
        emit("sample", **sample)
        enforce(sample, initial["swap_used_mib"])
        samples += 1
        for key in ("ram_available_mib", "swap_used_mib", "disk_free_mib", "disk_inodes",
                    "tmp_free_mib", "cpu_temp_c", "cpu_percent"):
            update_range(ranges, key, sample.get(key))
        update_range(ranges, "gpu_temp_c", max(row[0] for row in sample["gpu"]))
        update_range(ranges, "gpu_vram_mib", max(row[1] for row in sample["gpu"]))
        update_range(ranges, "gpu_util_percent", max(row[3] for row in sample["gpu"]))
        require(server.poll() is None and launcher.poll() is None, "Service exited unexpectedly")
        children = Path(f"/proc/{launcher.pid}/task/{launcher.pid}/children").read_text().split()
        child_identity = stable_children(child_identity, [process_identity(pid) for pid in children])
        proc_metrics = []
        for pid in children:
            status = Path(f"/proc/{pid}/status").read_text()
            rss = next((int(line.split()[1]) for line in status.splitlines()
                        if line.startswith("VmRSS:")), None)
            require(rss is not None and rss >= 0, "Process RSS unavailable")
            fds = len(list(Path(f"/proc/{pid}/fd").iterdir()))
            proc_metrics.append({"pid": int(pid), "rss_kib": rss, "fds": fds})
            update_range(ranges, f"pid_{pid}_rss_kib", rss)
            update_range(ranges, f"pid_{pid}_fds", fds)
        latest_processes = {row["pid"]: row for row in proc_metrics}
        emit("processes", children=proc_metrics)
        with client(8765, (profile_data(root) / "api-token").read_text().strip()) as c:
            started = time.monotonic()
            require(c.get("/health").status_code == 200, "Concurrent health probe failed")
            latency = round(time.monotonic() - started, 4)
            update_range(ranges, "health_seconds", latency)
            emit("health", seconds=latency)

    try:
        server = launch("ollama", ["ollama", "serve"],
                        environment=ollama_environment(env, managed_cuda=args.managed_cuda))
        deadline = time.monotonic() + 60
        with client(11434, timeout=2) as c:
            while time.monotonic() < deadline:
                require(server.poll() is None, "Ollama exited")
                try:
                    data = checked_response(c.get("/api/tags"))
                    require({m["name"]: m["digest"] for m in data["models"]} ==
                            {MODEL: DIGEST, EMBED: EMBED_DIGEST}, "Isolated catalog mismatch")
                    break
                except httpx.TransportError:
                    time.sleep(1)
            else:
                raise RuntimeError("Ollama readiness timeout")
        launcher = launch("launcher", [sys.executable, "-I", "-B", str(REPO / "scripts/start-profile.py"),
                                      "endurance", "--mode", "offline",
                                      *(["--packaged"] if args.release_digest is not None else [])],
                          environment=launcher_environment(env, packaged=args.release_digest is not None))
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            require(launcher.poll() is None, "Launcher exited")
            children = Path(f"/proc/{launcher.pid}/task/{launcher.pid}/children").read_text().split()
            if len(children) == 2 and (profile_data(root) / "api-token").exists():
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("Launcher readiness timeout")
        monitor()
        run_started = time.monotonic()
        number = 0
        while continue_rounds(number, time.monotonic()-run_started, duration):
            number += 1
            worker = launch(f"round-{number}", [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                            "_worker", str(root), str(number)])
            deadline = time.monotonic() + ROUND_TIMEOUT
            while worker.poll() is None:
                require(time.monotonic() < deadline, "Workload round deadline exceeded")
                monitor()
                time.sleep(SAMPLE_INTERVAL)
            require(worker.returncode == 0, f"Round {number} failed; see worker log")
            require(not group_alive(worker.pid), "Residual workload group")
            processes.remove(worker)
            for event in worker_evidence(root / f"round-{number}.log", number):
                if event["event"] in ("step", "benchmark"):
                    print(json.dumps(event), flush=True)
                if event["event"] == "step":
                    update_range(ranges, event["label"] + "_seconds", event["seconds"])
                elif event["event"] == "benchmark":
                    update_range(ranges, "benchmark_median_ms", event["median_ms"])
            with closing(sqlite3.connect((profile_data(root) / "nexus.db").as_uri()+"?mode=ro", uri=True)) as db:
                require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "SQLite quick_check failed")
            monitor()
            verify_candidate(args.expected_commit, args.release_digest)
            elapsed_round = time.monotonic() - run_started
            if warm_processes is None:
                warm_processes = latest_processes
            emit("round_pass", round=number, elapsed_seconds=round(elapsed_round, 3))
            hour = int(elapsed_round // 3600)
            if hour > last_summary_hour:
                last_summary_hour = hour
                verify_network()
                emit("hourly_summary", hour=hour, rounds=number, samples=samples, ranges=ranges,
                     process_growth=process_growth(warm_processes, latest_processes))
                reports(elapsed_round)
            if continue_rounds(number, time.monotonic()-run_started, duration):
                deadline = time.monotonic()+PAUSE
                while time.monotonic() < deadline:
                    monitor()
                    time.sleep(SAMPLE_INTERVAL)
        monitor()
        elapsed = time.monotonic() - run_started
        require_completion(elapsed, number, duration, minimum)
        verify_network()
        verify_candidate(args.expected_commit, args.release_digest)
    finally:
        failures = []
        for proc in reversed(processes):
            try:
                stop(proc)
            except Exception as exc:
                failures.append(str(exc))
        for pump in log_pumps:
            try:
                pump.finish()
            except Exception as exc:
                failures.append(str(exc))
        require(not failures, "Cleanup failed: " + "; ".join(failures))
    with closing(sqlite3.connect((profile_data(root) / "nexus.db").as_uri()+"?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Final SQLite integrity_check failed")
    reports(elapsed, final=True)
    emit("endurance_summary", rounds=number, samples=samples, ranges=ranges,
         process_growth=process_growth(warm_processes, latest_processes),
         initial_swap_mib=initial["swap_used_mib"], benchmark_exact_matches=number * 3)
    emit(pass_event, rounds=number, elapsed_seconds=round(elapsed, 3), root=str(root))


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    if len(sys.argv) == 4 and sys.argv[1] == "_worker":
        workload(Path(sys.argv[2]), int(sys.argv[3]))
    else:
        main()
