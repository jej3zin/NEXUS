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

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("validation_plan", HERE / "validation-plan.py")
planner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planner)


def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))


def validate(repo, base, head, service_unit):
    if not re.fullmatch(r"nexus-validation-[0-9a-f]{32}\.service", service_unit):
        raise PermissionError("Managed validation unit required")
    groups = Path("/proc/self/cgroup").read_text().splitlines()
    if not any(service_unit in line.split("/") for line in groups):
        raise PermissionError("Executor must run inside its managed unit")
    plan = planner.plan(repo, base, head)
    if os.getuid() == 0 or not shutil.which("bwrap"):
        raise RuntimeError("Rootless bubblewrap required")
    subprocess.run(["python3", str(HERE / "sandbox-check.py")], check=True, timeout=30)
    results = []
    with tempfile.TemporaryDirectory(prefix="nexus-validation-") as temp:
        root = Path(temp)
        source = root / "source"
        source.mkdir()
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
            cmd = [
                "bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                "--clearenv", "--ro-bind", "/usr", "/usr",
                "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
                "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dev", "/dev",
                "--tmpfs", "/tmp", "--dir", "/home", "--bind", str(source), "/work",
                "--setenv", "HOME", "/home", "--setenv", "PATH", "/usr/bin",
                "--setenv", "CARGO_NET_OFFLINE", "true",
                "--setenv", "UV_OFFLINE", "1", "--setenv", "npm_config_offline", "true",
                "--chdir", cwd, "--", *check["argv"],
            ]
            try:
                # The parent transient service bounds the complete executor and all descendants.
                result = subprocess.run(cmd, timeout=900, stdin=subprocess.DEVNULL,
                                        preexec_fn=limits)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
            results.append({"name": check["name"], "argv": check["argv"], "exit_code": code})
            if code:
                break
    return {"base_sha": base, "head_sha": head, "results": results,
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
    result = validate(args.repo.resolve(strict=True), args.base, args.head, args.service_unit)
    result["checked_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    result["executor_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    args.report_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=args.report_dir, prefix="report-",
                                     suffix=".json", delete=False) as report:
        json.dump(result, report, indent=2)
        report.write("\n")
        report.flush()
        os.fsync(report.fileno())
    print(json.dumps(result, indent=2))
    print("Report:", report.name)
    raise SystemExit(0 if result["state"] == "checks_completed" else 1)
