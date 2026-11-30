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


def validate(repo, base, head, service_unit, report_dir):
    if not re.fullmatch(r"nexus-validation-[0-9a-f]{32}\.service", service_unit):
        raise PermissionError("Managed validation unit required")
    groups = Path("/proc/self/cgroup").read_text().splitlines()
    if not any(service_unit in line.split("/") for line in groups):
        raise PermissionError("Executor must run inside its managed unit")
    plan = planner.plan(repo, base, head)
    report_dir = private_report_dir(report_dir)
    results = []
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
        # Archive avoids checking out candidate hooks or copying host credentials.
        archive = root / "candidate.tar"
        with archive.open("wb") as output:
            subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", head],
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
            cmd = sandbox.sandbox_prefix(shutil.which("bwrap"), run_home=run_home,
                                         config_dir=config_dir) + [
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
            if code:
                break
    return {"base_sha": base, "head_sha": head, "results": results, "preflight": preflight,
            "state": "checks_completed" if len(results) == len(plan["checks"]) and
            all(r["exit_code"] == 0 for r in results) else "blocked",
            "integration_allowed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--report-dir", required=True, type=Path)
    parser.add_argument("--service-unit", required=True)
    args = parser.parse_args()
    result = validate(args.repo.resolve(strict=True), args.base, args.head, args.service_unit, args.report_dir)
    result["checked_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result["executor_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    private_report_dir(args.report_dir)
    with tempfile.NamedTemporaryFile(mode="w", dir=args.report_dir, prefix="report-",
                                     suffix=".json", delete=False) as report:
        json.dump(result, report, indent=2)
        report.write("\n")
        report.flush()
        os.fsync(report.fileno())
    print(json.dumps(result, indent=2))
    print("Report:", report.name)
    raise SystemExit(0 if result["state"] == "checks_completed" else 1)
