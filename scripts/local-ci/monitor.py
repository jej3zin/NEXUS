#!/usr/bin/env python3
"""Read-only update discovery. Never executes candidate code or merges."""
import argparse
import datetime
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sqlite3
import stat
import re
from contextlib import closing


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


def record_discovery(root, result):
    """Both timers share one private journal; deduplicate each candidate pair."""
    if result.get("state") != "review_required":
        return
    base, head = result["base_sha"], result["head_sha"]
    if base == head or not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (base, head)):
        raise ValueError("Invalid discovery candidate")
    meta = root.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError("Unsafe local CI directory")
    path = root / "events.db"
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
            raise PermissionError("Unsafe local CI journal")
    finally:
        os.close(fd)
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=rw', uri=True, timeout=5)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS local_update_events (
            id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, actor TEXT NOT NULL,
            event TEXT NOT NULL, base_sha TEXT NOT NULL, head_sha TEXT NOT NULL)""")
        db.execute("""INSERT INTO local_update_events(timestamp,actor,event,base_sha,head_sha)
            SELECT ?, 'nexus', 'discovered', ?, ? WHERE NOT EXISTS (
            SELECT 1 FROM local_update_events WHERE event='discovered' AND base_sha=? AND head_sha=?)""",
            (datetime.datetime.now(datetime.timezone.utc).isoformat(), base, head, base, head))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--manual", action="store_true")
    args = parser.parse_args()
    try:
        from update_settings import config_dir, discovery_gate
        denial = discovery_gate(config_dir(), manual=args.manual, network=args.allow_network)
        if denial:
            publish(args.state, {"state": denial})
            return 0
        result = inspect(args.repo.resolve(strict=True), args.allow_network)
        args.state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        record_discovery(args.state.parent, result)
    except (ImportError, OSError, subprocess.SubprocessError, sqlite3.Error, ValueError) as exc:
        publish(args.state, {"state": "blocked", "error": type(exc).__name__})
        return 1
    publish(args.state, result)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
