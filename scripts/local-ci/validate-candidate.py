#!/usr/bin/env python3
"""Manual experimental validation; results never authorize integration."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import resource
import re
import datetime
import hashlib
import stat

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("validation_plan", HERE / "validation-plan.py")
planner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planner)
probe_spec = importlib.util.spec_from_file_location("sandbox_check", HERE / "sandbox-check.py")
sandbox = importlib.util.module_from_spec(probe_spec)
probe_spec.loader.exec_module(sandbox)
seed_spec = importlib.util.spec_from_file_location("offline_bundle", HERE / "offline-bundle.py")
seed = importlib.util.module_from_spec(seed_spec)
seed_spec.loader.exec_module(seed)


def trusted_module(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def package_probe(package, head, config_dir, root):
    home = root / "package-probe-home"
    home.mkdir(mode=0o700)
    command = sandbox.sandbox_prefix(shutil.which("bwrap"), run_home=home,
                                     config_dir=config_dir) + [
        "--ro-bind", str(package), "/release",
        "--ro-bind", str(HERE / "package-health.py"), "/probe.py",
        "--chdir", "/release", "--", "/usr/bin/python3", "-I", "-B", "/probe.py", head,
    ]
    subprocess.run(command, check=True, timeout=90, stdin=subprocess.DEVNULL,
                   preexec_fn=limits)


def check_timeout(name):
    # Bounded extra time for cold Rust builds under a two-CPU quota.
    return {"rust": 1800, "release": 2700}.get(name, 900)


def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))


def private_report_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    meta = path.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError("Unsafe validation report directory")
    return path


def compiler_host_identity():
    """Trusted executor observation, before any candidate code is executed."""
    executable = Path("/usr/bin/cc").resolve(strict=True)
    info = executable.stat()
    if (executable.parent != Path("/usr/bin")
            or not re.fullmatch(r"(?:[A-Za-z0-9_.+-]+-)?(?:gcc|clang|cc)(?:-[0-9][0-9.]*)?", executable.name)
            or not stat.S_ISREG(info.st_mode) or info.st_uid != 0
            or info.st_mode & 0o022 or not info.st_mode & 0o111
            or not 0 < info.st_size <= 128 * 1024**2):
        raise PermissionError("Host compiler identity unavailable")
    with executable.open("rb") as stream:
        sha = hashlib.file_digest(stream,"sha256").hexdigest()
        after = os.fstat(stream.fileno())
    if (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns,info.st_mode,info.st_uid) != (
            after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_mode,after.st_uid):
        raise PermissionError("Host compiler changed during observation")
    return {"path":str(executable),"uid":info.st_uid,"mode":info.st_mode,
            "sha256":sha,"overflow_uid":int(Path("/proc/sys/kernel/overflowuid").read_text().strip())}


def task_budget_snapshot(service_unit, *, cgroup_file=Path("/proc/self/cgroup"),
                         cgroup_root=Path("/sys/fs/cgroup")):
    """Observe this service's cgroup-v2 task counters; never grant authority."""
    if not re.fullmatch(r"nexus-validation-[0-9a-f]{32}\.service", service_unit):
        return {"available": False, "reason": "invalid_unit"}
    try:
        matches = [line.removeprefix("0::") for line in cgroup_file.read_text().splitlines()
                   if line.startswith("0::")]
        if len(matches) != 1 or not matches[0].startswith("/"):
            raise ValueError("Missing unified cgroup")
        relative = Path(matches[0].lstrip("/"))
        if relative.name != service_unit or ".." in relative.parts:
            raise ValueError("Wrong managed unit")
        root = cgroup_root.resolve(strict=True)
        group = (root / relative).resolve(strict=True)
        if group == root or not group.is_relative_to(root) or group.name != service_unit:
            raise ValueError("Invalid cgroup location")

        def number(value):
            if not re.fullmatch(r"[0-9]+", value):
                raise ValueError("Invalid task counter")
            return int(value)

        def read(name):
            return (group / name).read_text().strip()

        limit = read("pids.max")
        events = {}
        for line in read("pids.events").splitlines():
            name, value = line.split()
            if name in events:
                raise ValueError("Duplicate task event")
            events[name] = number(value)
        return {"available": True, "current": number(read("pids.current")),
                "limit": "max" if limit == "max" else number(limit),
                "peak": number(read("pids.peak")), "max_events": events["max"]}
    except (OSError, ValueError, KeyError):
        # Missing kernel telemetry is not a zero counter or proof of success.
        return {"available": False, "reason": "cgroup_task_counters_unavailable"}


def validate(repo, base, head, service_unit, report_dir, *, export_release=False):
    if not re.fullmatch(r"nexus-validation-[0-9a-f]{32}\.service", service_unit):
        raise PermissionError("Managed validation unit required")
    groups = Path("/proc/self/cgroup").read_text().splitlines()
    if not any(service_unit in line.split("/") for line in groups):
        raise PermissionError("Executor must run inside its managed unit")
    plan = planner.plan(repo, base, head)
    report_dir = private_report_dir(report_dir)
    results = []
    artifact = None
    export_error = None
    # Stage under the trusted private report directory instead of host /tmp.
    # Only the candidate source subtree is mounted inside its sandbox.
    with tempfile.TemporaryDirectory(prefix=".validation-", dir=report_dir) as temp:
        root = Path(temp)
        source = root / "source"
        source.mkdir()
        run_home = root / "home"
        run_home.mkdir(mode=0o700)
        config_dir = sandbox.write_guest_config(root / "etc")
        bundle = report_dir.parent / "offline-bundle"
        bundle_info = None
        try:
            if bundle.exists() or bundle.is_symlink():
                bundle_info = seed.clone_seed(bundle, run_home)
        except (OSError, ValueError, RuntimeError) as exc:
            return {"base_sha": base, "head_sha": head, "results": [],
                    "state": "blocked", "preflight": {"ready": False,
                        "reason": "dependency_seed_invalid", "error": type(exc).__name__},
                    "integration_allowed": False}
        preflight = sandbox.probe(toolchain=True, run_home=run_home)
        preflight["dependency_seed"] = bundle_info
        if not preflight["ready"]:
            return {"base_sha": base, "head_sha": head, "results": [],
                    "state": "blocked", "preflight": preflight,
                    "integration_allowed": False}
        graphics = sandbox.graphics_probe()
        preflight["graphics"] = graphics
        if not graphics["ready"]:
            return {"base_sha": base, "head_sha": head, "results": [],
                    "state": "blocked", "preflight": preflight,
                    "integration_allowed": False}
        try:
            host_compiler = compiler_host_identity()
        except (OSError,ValueError):
            preflight.update(ready=False,reason="host_compiler_identity_unavailable")
            return {"base_sha":base,"head_sha":head,"results":[],"state":"blocked",
                    "preflight":preflight,"integration_allowed":False}
        preflight["host_compiler_identity"]=host_compiler
        print("HOST COMPILER IDENTITY:", json.dumps(host_compiler,sort_keys=True),flush=True)
        # Archive avoids checking out candidate hooks or copying host credentials.
        archive = root / "candidate.tar"
        with archive.open("wb") as output:
            subprocess.run(["/usr/bin/git", "--no-replace-objects", "-C", str(repo),
                            "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                            "archive", "--format=tar", head],
                           env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1",
                                "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
                           stdout=output, check=True, timeout=120, preexec_fn=limits)
        import tarfile
        with tarfile.open(archive) as tar:
            members = tar.getmembers()
            if len(members) > 50000 or sum(m.size for m in members) > 512 * 1024**2:
                raise RuntimeError("Candidate archive exceeds limits")
            if any(not (m.isfile() or m.isdir()) for m in members):
                raise RuntimeError("Candidate archive contains unsupported links or special files")
            tar.extractall(source, members=members, filter="data")
        for check in plan["checks"]:
            cwd = "/work/" + check["cwd"]
            # Only the backend pytest fixture consumes this evidence. Production
            # compiler admission never reads it or accepts an overflow owner.
            test_env = (["--setenv","NEXUS_TEST_COMPILER_HOST_PROOF",
                         json.dumps(host_compiler,sort_keys=True,separators=(",",":"))]
                        if check["argv"] == ["uv","run","--locked","--offline","pytest","-v"] else [])
            cmd = sandbox.sandbox_prefix(shutil.which("bwrap"), run_home=run_home,
                                         config_dir=config_dir) + test_env + [
                "--bind", str(source), "/work",
                "--chdir", cwd, "--", *check["argv"],
            ]
            print("CHECK START:", check["name"], json.dumps(check["argv"]), flush=True)
            try:
                # The parent transient service bounds the complete executor and all descendants.
                result = subprocess.run(cmd, timeout=check_timeout(check["name"]), stdin=subprocess.DEVNULL,
                                        preexec_fn=limits)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
            print("CHECK EXIT:", check["name"], code, flush=True)
            results.append({"name": check["name"], "argv": check["argv"], "exit_code": code})
            if check["name"] == "native_smoke":
                preflight["native_smoke_task_budget"] = task_budget_snapshot(service_unit)
                print("NATIVE SMOKE TASK BUDGET:", json.dumps(
                    preflight["native_smoke_task_budget"], sort_keys=True), flush=True)
            if code:
                break
        if export_release and len(results) == len(plan["checks"]) and all(r["exit_code"] == 0 for r in results):
            try:
                if bundle_info is None or bundle_info != {"version": 1, **seed.inventory(bundle / "home", independent=True)}:
                    raise PermissionError("Export requires unchanged reviewed dependency seed")
                exporter = trusted_module("export_release")
                integrity = trusted_module("release_integrity")
                artifact = exporter.export(source, bundle / "home", report_dir, head=head,
                    probe=lambda package, sha: package_probe(package, sha, config_dir, root),
                    digest=integrity.tree_digest)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                export_error = type(exc).__name__
                print("PACKAGE EXPORT BLOCKED:", str(exc)[:500], flush=True)
    return {"base_sha": base, "head_sha": head, "results": results, "preflight": preflight,
            "state": "checks_completed" if len(results) == len(plan["checks"]) and
            all(r["exit_code"] == 0 for r in results) and (not export_release or artifact is not None) else "blocked",
            "artifact": artifact, "export_error": export_error,
            "integration_allowed": False}


def publish_report(report_dir, service_unit, result):
    """Publish exactly one durable report for this managed invocation."""
    if not re.fullmatch(r"nexus-validation-[0-9a-f]{32}\.service", service_unit):
        raise ValueError("Invalid report unit")
    report_dir = private_report_dir(report_dir)
    target = report_dir / ("report-" + service_unit.removesuffix(".service") + ".json")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=report_dir, prefix=".report-",
                                         suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(result, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        # No replacement, even if a report for this invocation already exists.
        os.link(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    fd = os.open(report_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--report-dir", required=True, type=Path)
    parser.add_argument("--service-unit", required=True)
    parser.add_argument("--export-release", action="store_true")
    args = parser.parse_args()
    result = validate(args.repo.resolve(strict=True), args.base, args.head, args.service_unit, args.report_dir, export_release=args.export_release)
    result["service_unit"] = args.service_unit
    result["task_budget"] = task_budget_snapshot(args.service_unit)
    result["checked_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result["executor_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    report = publish_report(args.report_dir, args.service_unit, result)
    print(json.dumps(result, indent=2))
    print("Report:", report)
    raise SystemExit(0 if result["state"] == "checks_completed" else 1)
