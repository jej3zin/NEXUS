#!/usr/bin/env python3
"""Generate a reviewable validation plan; execution requires a separate sandbox."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

# Xvfb must write to a real guest file, not a systemd journal socket.
XVFB_WRAPPER = """log=$(mktemp /tmp/nexus-xvfb.XXXXXXXX) || exit 1
trap 'rm -f "$log"' EXIT
printf '%s\\n' 'NEXUS: starting isolated Xvfb' >&2
xvfb-run -a -e "$log" "$@"
code=$?
if [ -s "$log" ]; then
    printf '%s\\n' '=== Xvfb diagnostics ===' >&2
    tail -c 16384 -- "$log" >&2
fi
printf 'NEXUS: Xvfb command exited %s\\n' "$code" >&2
exit "$code"
"""


CHECKS = (
    ("backend", "apps/backend", ("uv", "sync", "--locked", "--offline")),
    ("backend", "apps/backend", ("uv", "run", "--locked", "--offline", "pytest", "-v")),
    ("local_ci", "apps/backend", ("uv", "run", "--locked", "--offline", "pytest", "-v", "../../scripts/local-ci")),
    ("frontend", "apps/desktop", ("npm", "ci", "--offline")),
    ("frontend", "apps/desktop", ("npm", "test")),
    ("frontend", "apps/desktop", ("npm", "run", "build")),
    ("rust", "apps/desktop", ("cargo", "check", "--locked", "--offline", "--manifest-path", "src-tauri/Cargo.toml")),
    ("rust", "apps/desktop", ("cargo", "test", "--locked", "--offline", "--manifest-path", "src-tauri/Cargo.toml", "--all-targets")),
    ("release", "apps/desktop", ("npm", "run", "tauri", "--", "build", "--no-bundle", "--", "--locked")),
    ("native_smoke", "apps/desktop", ("uv", "run", "--project", "../backend", "--locked", "--offline", "--with", "selenium>=4.30,<5", "/bin/sh", "-c", XVFB_WRAPPER, "nexus-native-smoke", "python", "-u", "smoke_native.py", "src-tauri/target/release/nexus-desktop", "--expect-resource-denial")),
)


def git(repo, *args):
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}
    return subprocess.run(["/usr/bin/git", "--no-replace-objects", "-C", str(repo),
                           "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args],
                          env=env, check=True, timeout=10)


def plan(repo, base, head):
    for sha in (base, head):
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("Full commit SHA required")
        git(repo, "cat-file", "-e", sha + "^{commit}")
    if base == head:
        raise ValueError("No update candidate")
    git(repo, "merge-base", "--is-ancestor", base, head)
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
