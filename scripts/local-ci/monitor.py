#!/usr/bin/env python3
"""Offline, read-only discovery in a trusted checkout; no candidate execution."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import tempfile

from update_settings import config_dir, discovery_gate

SHA = re.compile(r"[0-9a-f]{40}")
STATE_NAMES = {"status.json", "remote-status.json"}


def private(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or (not directory and info.st_nlink != 1)):
        raise PermissionError("Unsafe monitor state")
    if path.resolve(strict=True) != path:
        raise PermissionError("Noncanonical monitor state")
    return path


def git(repo, *args, check=True):
    # Do not inherit Git overrides, credentials, executable paths or proxies.
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "LC_ALL": "C",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_TERMINAL_PROMPT": "0",
           "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "",
           "GIT_OPTIONAL_LOCKS": "0"}
    return subprocess.run(["/usr/bin/git", "--no-replace-objects", "-C", str(repo),
        "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
        "-c", "core.untrackedCache=false", "-c", "core.attributesFile=/dev/null",
        "-c", "protocol.allow=never", *args], env=env, capture_output=True,
        text=True, check=check, timeout=30, stdin=subprocess.DEVNULL)


def inspect(repo):
    repo = Path(repo).absolute()
    if repo.resolve(strict=True) != repo or not repo.is_dir():
        raise ValueError("Canonical trusted checkout required")
    if Path(git(repo, "rev-parse", "--show-toplevel").stdout.strip()) != repo:
        raise ValueError("Expected checkout root")
    # A status operation can invoke configured clean filters. Refuse those
    # configurations instead of running them from a discovery service.
    keys = git(repo, "config", "--name-only", "--list").stdout.splitlines()
    if any(key.lower().startswith("filter.") for key in keys):
        raise PermissionError("Configured Git filters require review")
    if os.path.lexists(repo / ".gitmodules"):
        raise PermissionError("Submodule checkout requires review")
    base = git(repo, "rev-parse", "--verify", "HEAD^{commit}").stdout.strip()
    head = git(repo, "rev-parse", "--verify", "refs/remotes/origin/master^{commit}").stdout.strip()
    if not SHA.fullmatch(base) or not SHA.fullmatch(head):
        raise ValueError("Invalid commit identity")
    if base != head:
        ancestry = git(repo, "merge-base", "--is-ancestor", base, head, check=False)
        if ancestry.returncode != 0:
            raise ValueError("Candidate is not a descendant of selected checkout")
    dirty = bool(git(repo, "status", "--porcelain", "--ignore-submodules=all").stdout)
    # Re-read the identities after status; never publish a torn observation.
    if (git(repo, "rev-parse", "--verify", "HEAD^{commit}").stdout.strip() != base
            or git(repo, "rev-parse", "--verify", "refs/remotes/origin/master^{commit}").stdout.strip() != head):
        raise RuntimeError("Git references changed during observation")
    return {"base_sha": base, "head_sha": head, "dirty": dirty,
            "update_available": base != head, "network_requested": False,
            "state": "review_required" if base != head else "up_to_date"}


def state_path(path, *, remote=False):
    path = Path(path).absolute()
    if path.name != ("remote-status.json" if remote else "status.json"):
        raise ValueError("Unexpected monitor report name")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(path.parent, True)
    if os.path.lexists(path):
        private(path)
    return path


def publish(path, result):
    private(path.parent, True)
    if path.name not in STATE_NAMES:
        raise ValueError("Unexpected monitor report name")
    if os.path.lexists(path):
        private(path)
    result = dict(result, checked_at=datetime.now(timezone.utc).isoformat())
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".monitor-",
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(result, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)


# Standalone installed monitor has no dependency on the candidate backend.
# Keep this schema contract identical to nexus.local_update_status.EVENT_TABLE.
EVENT_TABLE = """CREATE TABLE IF NOT EXISTS local_update_events (
    id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, actor TEXT NOT NULL,
    event TEXT NOT NULL, base_sha TEXT NOT NULL, head_sha TEXT NOT NULL)"""


def check_event_table(db):
    """Reject views, altered layouts and triggers before reading or appending evidence."""
    row = db.execute("SELECT type,sql FROM sqlite_schema WHERE name='local_update_events'").fetchone()
    if row is None or row[0] != "table" or not isinstance(row[1], str):
        raise sqlite3.DatabaseError("Invalid update journal schema")
    def normalized(sql):
        return " ".join(sql.split()).replace(" IF NOT EXISTS ", " ", 1)
    if normalized(row[1]) != normalized(EVENT_TABLE):
        raise sqlite3.DatabaseError("Invalid update journal schema")
    if db.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger' AND tbl_name='local_update_events'").fetchone():
        raise sqlite3.DatabaseError("Unexpected update journal trigger")


def record_discovery(root, result):
    if result.get("state") != "review_required":
        return
    base, head = result["base_sha"], result["head_sha"]
    if base == head or not all(SHA.fullmatch(sha) for sha in (base, head)):
        raise ValueError("Invalid discovery identity")
    private(root, True)
    path = root / "events.db"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(fd)
    private(path)
    # Same schema as UpdateJournal, with serialized deduplication for discovery.
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=2)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE")
        db.execute(EVENT_TABLE)
        check_event_table(db)
        db.execute("""INSERT INTO local_update_events(timestamp,actor,event,base_sha,head_sha)
            SELECT ?, 'nexus', 'discovered', ?, ? WHERE NOT EXISTS (
            SELECT 1 FROM local_update_events WHERE event='discovered' AND base_sha=? AND head_sha=?)""",
            (datetime.now(timezone.utc).isoformat(), base, head, base, head))


def run(repo, path, *, manual=False, network=False, config=None):
    path = state_path(path, remote=network)
    try:
        denial = discovery_gate(config if config is not None else config_dir(),
                                manual=manual, network=network)
        if denial:
            result = {"state": denial}
        elif network:
            # A legacy preference marker is not a reviewed remote transport
            # authorization. Retain the CLI contract without making requests.
            result = {"state": "network_denied"}
        else:
            result = inspect(repo)
            record_discovery(path.parent, result)
        publish(path, result)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, sqlite3.Error) as exc:
        publish(path, {"state": "blocked", "error": type(exc).__name__})
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--allow-network", action="store_true",
                        help="Reserved compatibility option; remote transport remains blocked")
    args = parser.parse_args()
    if os.getuid() == 0:
        parser.error("Rootless discovery required")
    os.umask(0o077)
    return run(args.repo, args.state, manual=args.manual, network=args.allow_network)


if __name__ == "__main__":
    raise SystemExit(main())
