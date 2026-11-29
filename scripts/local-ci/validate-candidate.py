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

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("validation_plan", HERE / "validation-plan.py")
planner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(planner)


def validate(repo, base, head):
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
                           stdout=output, check=True, timeout=120)
        import tarfile
        with tarfile.open(archive) as tar:
            tar.extractall(source, filter="data")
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
                result = subprocess.run(cmd, timeout=900, stdin=subprocess.DEVNULL)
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
    args = parser.parse_args()
    result = validate(args.repo.resolve(strict=True), args.base, args.head)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["state"] == "checks_completed" else 1)
