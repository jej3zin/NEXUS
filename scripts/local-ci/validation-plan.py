#!/usr/bin/env python3
"""Generate a reviewable validation plan; execution requires a separate sandbox."""
import argparse
import json
from pathlib import Path
import re
import subprocess

CHECKS = (
    ("backend", "apps/backend", ("uv", "sync", "--locked", "--offline")),
    ("backend", "apps/backend", ("uv", "run", "--locked", "--offline", "pytest", "-v")),
    ("local_ci", "apps/backend", ("uv", "run", "--locked", "--offline", "pytest", "-v", "../../scripts/local-ci")),
    ("frontend", "apps/desktop", ("npm", "ci", "--offline")),
    ("frontend", "apps/desktop", ("npm", "test")),
    ("frontend", "apps/desktop", ("npm", "run", "build")),
    ("rust", "apps/desktop", ("cargo", "check", "--locked", "--offline", "--manifest-path", "src-tauri/Cargo.toml")),
    ("release", "apps/desktop", ("npm", "run", "tauri", "--", "build", "--no-bundle")),
    ("native_smoke", "apps/desktop", ("uv", "run", "--project", "../backend", "--locked", "--offline", "--with", "selenium>=4.30,<5", "xvfb-run", "-a", "-e", "/dev/stderr", "python", "smoke_native.py", "src-tauri/target/release/nexus-desktop")),
)


def plan(repo, base, head):
    for sha in (base, head):
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("Full commit SHA required")
        subprocess.run(["git", "-C", str(repo), "cat-file", "-e", sha + "^{commit}"],
                       check=True, timeout=10)
    if base == head:
        raise ValueError("No update candidate")
    subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", base, head],
                   check=True, timeout=10)
    return {
        "base_sha": base, "head_sha": head,
        "state": "awaiting_isolated_executor",
        "network_allowed": False,
        "checks": [{"name": name, "cwd": cwd, "argv": list(argv)}
                   for name, cwd, argv in CHECKS],
        "passed_checks": [],
        "integration_allowed": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    print(json.dumps(plan(args.repo, args.base, args.head), indent=2))
