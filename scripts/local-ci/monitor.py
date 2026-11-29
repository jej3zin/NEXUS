#!/usr/bin/env python3
"""Read-only update discovery. Never executes candidate code or merges."""
import argparse
import datetime
import json
import os
from pathlib import Path
import subprocess
import tempfile


def git(repo, *args):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
         "-c", "core.fsmonitor=false", *args],
        check=True, capture_output=True, text=True, timeout=120, env=env,
    ).stdout.strip()


def inspect(repo, allow_network=False):
    if allow_network:
        git(repo, "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
            "fetch", "--no-tags", "--no-recurse-submodules",
            "https://github.com/jej3zin/NEXUS.git",
            "+refs/heads/master:refs/remotes/origin/master")
    base = git(repo, "rev-parse", "--verify", "HEAD^{commit}")
    head = git(repo, "rev-parse", "--verify", "refs/remotes/origin/master^{commit}")
    return {
        "base_sha": base, "head_sha": head,
        "update_available": base != head,
        "dirty": bool(git(repo, "status", "--porcelain")),
        "network_requested": allow_network,
        "state": "review_required" if base != head else "up_to_date",
    }


def publish(path, result):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    result["checked_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        temporary = Path(f.name)
        try:
            json.dump(result, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--allow-network", action="store_true")
    args = parser.parse_args()
    try:
        result = inspect(args.repo.resolve(strict=True), args.allow_network)
    except (OSError, subprocess.SubprocessError) as exc:
        publish(args.state, {"state": "blocked", "error": type(exc).__name__})
        return 1
    publish(args.state, result)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
