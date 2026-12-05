#!/usr/bin/env python3
"""Exercise actual periodic collection in a disposable Linux desktop profile.

No inference, fault injection, installed Local CI, or production data access.
Requires a previously built reviewed desktop and loopback-only namespace.
"""
import argparse
from contextlib import closing, contextmanager
import hashlib
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

from endurance_pilot import REPO, BACKEND, require, emit, verify_head, verify_network, client, stop, group_alive

PROFILE = "operational-smoke"
BASE = "/api/v1/resources/"
ROUTES = ("operational-monitor", "operational-history", "operational-review",
          "operational-alerts", "operational-investigation", "operational-reproduction",
          "operational-corrections")


def data_path(root):
    return root / "data/nexus-profiles" / PROFILE / "data/nexus/foundation"


def isolated_environment(root):
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "DISPLAY", "XAUTHORITY")
           if key in os.environ}
    for key, dirname in (("HOME", "home"), ("XDG_DATA_HOME", "data"),
                          ("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"),
                          ("XDG_CACHE_HOME", "cache"), ("XDG_RUNTIME_DIR", "runtime"),
                          ("TMPDIR", "tmp")):
        folder = root / dirname
        folder.mkdir(mode=0o700, exist_ok=True)
        env[key] = str(folder)
    env["TMP"] = env["TEMP"] = env["TMPDIR"]
    env.update(NEXUS_GITHUB_AUTH="0", OLLAMA_NO_CLOUD="1", OLLAMA_HOST="127.0.0.1:11434")
    return env


def ready_sample(report, minimum):
    if report.get("state") not in ("observing", "needs_review") or report.get("samples", 0) < minimum:
        return False
    latest = report.get("latest") or {}
    return (latest.get("database") == "ok" and latest.get("desktop_state") == "observed"
            and all(type(latest.get(key)) is int and latest[key] > 0 for key in
                    ("rss_bytes", "fds", "backend_tree_rss_bytes", "backend_tree_fds",
                     "backend_tree_processes", "desktop_tree_rss_bytes",
                     "desktop_tree_fds", "desktop_tree_processes")))


def read_api(c, route):
    response = c.get(BASE + route)
    response.raise_for_status()
    return response.json()


def wait_observation(c, launcher, minimum, deadline_seconds=210):
    deadline = time.monotonic() + deadline_seconds
    while time.monotonic() < deadline:
        require(launcher.poll() is None, "Launcher stopped during observation")
        report = read_api(c, "operational-monitor")
        if ready_sample(report, minimum):
            latest = report["latest"]
            emit("observed", samples=report["samples"], signals=report["signals"],
                 backend_tree_processes=latest["backend_tree_processes"],
                 backend_tree_rss_bytes=latest["backend_tree_rss_bytes"],
                 desktop_tree_processes=latest["desktop_tree_processes"],
                 desktop_tree_rss_bytes=latest["desktop_tree_rss_bytes"],
                 desktop_tree_fds=latest["desktop_tree_fds"],
                 sample_age_seconds=report["sample_age_seconds"])
            return report
        time.sleep(2)
    raise RuntimeError("No complete periodic backend/desktop observation within deadline")


@contextmanager
def launched(root, env, label):
    with (root / (label + ".log")).open("x") as log:
        launcher = subprocess.Popen([sys.executable, str(REPO / "scripts/start-profile.py"),
                                     PROFILE, "--mode", "offline"],
                                    env=env, stdout=log, stderr=subprocess.STDOUT,
                                    start_new_session=True)
        try:
            import httpx
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                require(launcher.poll() is None, "Launcher exited during startup")
                try:
                    token = (data_path(root) / "api-token").read_text().strip()
                    require(re.fullmatch(r"[0-9a-f]{64}", token), "Unexpected credential format")
                    with client(8765, token) as c:
                        response = c.get("/health")
                        if response.status_code == 200 and response.json().get("database") == "ok":
                            break
                except (FileNotFoundError, httpx.TransportError):
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("Backend readiness timeout")
            with client(8765, token) as c:
                yield launcher, c
            # Normal termination is required for a pass; emergency cleanup in finally.
            require(launcher.poll() is None, "Unexpected launcher termination")
            launcher.terminate()
            require(launcher.wait(timeout=15) == 143, "Unexpected launcher exit code")
        finally:
            stop(launcher)
        require(not group_alive(launcher.pid), "Residual launcher process group")
        emit("lifecycle_stopped", phase=label)


def verify_history(rows):
    require(bool(rows) and all(row["count"] > 0 for row in rows), "Missing persisted observations")
    require(any(row["metrics"]["desktop_tree_rss_bytes"] is not None for row in rows),
            "No persisted desktop evidence")


def unprivileged_user(uid, mapping):
    if uid != 0:
        return True
    # unshare -Urn maps a single normal host UID to namespace UID 0.
    rows = [line.split() for line in mapping.splitlines() if line.strip()]
    return (len(rows) == 1 and len(rows[0]) == 3 and rows[0][0] == "0"
            and rows[0][1].isdigit() and int(rows[0][1]) > 0 and rows[0][2] == "1")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    require(args.confirm and unprivileged_user(os.getuid(), Path("/proc/self/uid_map").read_text()),
            "Explicit normal-user test confirmation required")
    require(re.fullmatch(r"[0-9a-f]{40}", args.expected_commit), "Exact commit required")
    verify_head(args.expected_commit)
    verify_network()
    require(os.environ.get("DISPLAY") and os.environ.get("XAUTHORITY"), "Use isolated Xvfb")
    binary = REPO / "apps/desktop/src-tauri/target/release/nexus-desktop"
    require(binary.is_file() and os.access(binary, os.X_OK), "Build reviewed desktop release first")
    with binary.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(prefix="nexus-operational-smoke-")).resolve()
    emit("start", root=str(root), commit=args.expected_commit, desktop_sha256=digest)
    env = isolated_environment(root)
    with launched(root, env, "first") as (launcher, c):
        with client(8765) as unauthenticated:
            for route in ROUTES:
                require(unauthenticated.get(BASE + route).status_code == 401, "Authentication missing")
        first = wait_observation(c, launcher, 1)
        wait_observation(c, launcher, first["samples"] + 1)
        history = read_api(c, "operational-history")
        require(history["state"] == "available", "History unavailable")
        deadline = time.monotonic() + 310
        while not any(row["metrics"]["desktop_tree_rss_bytes"] is not None for row in history["items"]):
            require(launcher.poll() is None and time.monotonic() < deadline, "No persisted desktop evidence")
            time.sleep(2)
            history = read_api(c, "operational-history")
            require(history["state"] == "available", "History unavailable")
        verify_history(history["items"])
        for route in ROUTES:
            read_api(c, route)
        require(c.post("/api/v1/guardian/stop").json() == {"stopped": True}, "Test stop failed")
        for route in ROUTES:
            require(c.get(BASE + route).status_code == 403, "Guardian revocation failed")
        emit("guardian_revocation_pass", routes=len(ROUTES))
        require(c.post("/api/v1/guardian/resume").json() == {"stopped": False}, "Test resume failed")
        report = read_api(c, "operational-monitor")
        # No old session may remain visible after epoch change.
        require(report["samples"] <= 1, "Revoked samples replayed")
        saved = read_api(c, "operational-history")["items"]
        verify_history(saved)
    with launched(root, env, "restart") as (launcher, c):
        history = read_api(c, "operational-history")
        require(history["state"] == "available", "History unavailable after restart")
        require(all(row in history["items"] for row in saved), "Prior history changed after restart")
        emit("history_restart_pass", buckets=len(saved))
    with closing(sqlite3.connect(data_path(root).joinpath("nexus.db").as_uri()+"?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Database integrity failed")
    verify_head(args.expected_commit)
    verify_network()
    emit("OPERATIONAL_SMOKE_PASS", root=str(root), commit=args.expected_commit)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    main()
