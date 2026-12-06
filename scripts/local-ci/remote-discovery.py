#!/usr/bin/env python3
"""Explicit operator-only remote metadata discovery. No fetch or installation."""
import argparse
import http.client
import json
import multiprocessing
import os
from pathlib import Path
import resource
import sqlite3
import re
import ssl
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "apps/backend")]

import monitor
from update_settings import config_dir, discovery_gate
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.local_update_status import _unique_object, _reject_constant

ACTION = "local_update.discover.remote"
PUBLISH = "local_update.discover.publish"
HOST = "api.github.com"
REPO = "/repos/jej3zin/NEXUS"
REF = REPO + "/git/ref/heads/master"
MAX_BODY = 1024 * 1024
DEADLINE = 25


def request_json(path):
    # No redirects, proxy, arbitrary host, cookies or inherited credentials.
    if path != REF and not re.fullmatch(re.escape(REPO) + r"/compare/[0-9a-f]{40}\.\.\.[0-9a-f]{40}\?per_page=1", path):
        raise ValueError("Unapproved remote request path")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    connection = http.client.HTTPSConnection(HOST, timeout=5, context=context)
    try:
        connection.request("GET", path, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "NEXUS-Local-CI",
            "X-GitHub-Api-Version": "2022-11-28",
            "Accept-Encoding": "identity",
        })
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError("Remote metadata unavailable")
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError("Remote response exceeds budget")
        result = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if not isinstance(result, dict):
            raise ValueError("Invalid remote response")
        return result
    finally:
        connection.close()


def remote_identity(base, *, read=None):
    if not isinstance(base, str) or not monitor.SHA.fullmatch(base):
        raise ValueError("Exact base identity required")
    read = request_json if read is None else read
    ref = read(REF)
    obj = ref.get("object")
    if ref.get("ref") != "refs/heads/master" or not isinstance(obj, dict) or obj.get("type") != "commit":
        raise ValueError("Invalid official ref metadata")
    head = obj.get("sha")
    if not isinstance(head, str) or not monitor.SHA.fullmatch(head):
        raise ValueError("Invalid remote commit")
    if head != base:
        comparison = read(REPO + "/compare/" + base + "..." + head + "?per_page=1")
        if (comparison.get("status") != "ahead"
                or comparison.get("base_commit", {}).get("sha") != base
                or comparison.get("merge_base_commit", {}).get("sha") != base
                or type(comparison.get("ahead_by")) is not int or comparison["ahead_by"] < 1
                or type(comparison.get("behind_by")) is not int or comparison["behind_by"] != 0):
            raise ValueError("Remote candidate ancestry not established")
    return head


def worker(connection, base):
    try:
        for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE"):
            os.environ.pop(name, None)
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2, 256 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        connection.send(("ok", remote_identity(base)))
    except Exception:
        # No raw server messages, URLs containing user data, or credentials.
        connection.send(("blocked", None))
    finally:
        connection.close()


def observe(base, check, *, timeout=DEADLINE, target=None):
    if not 0 < timeout <= DEADLINE:
        raise ValueError("Invalid remote timeout")
    check()
    ctx = multiprocessing.get_context("fork")
    reader, writer = ctx.Pipe(duplex=False)
    process = ctx.Process(target=worker if target is None else target, args=(writer, base), daemon=True)
    deadline = time.monotonic() + timeout
    try:
        process.start()
        writer.close()
        while True:
            check()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Remote discovery deadline exceeded")
            if reader.poll(min(0.1, remaining)):
                status, head = reader.recv()
                check()
                if status != "ok" or not isinstance(head, str) or not monitor.SHA.fullmatch(head):
                    raise RuntimeError("Remote discovery failed")
                return head
            if not process.is_alive():
                raise RuntimeError("Remote discovery worker exited")
    finally:
        writer.close()
        reader.close()
        if process.pid is not None:
            if process.is_alive():
                process.terminate()
            process.join(timeout=1)
            if process.is_alive():
                process.kill()
                process.join(timeout=1)
            if process.is_alive():
                raise RuntimeError("Remote discovery worker did not stop")
            process.close()


def discover(repo, path, config, guardian, *, confirmed=False, transport=None):
    if confirmed is not True or not guardian.shared_control:
        raise PermissionError("Explicit operator confirmation and independent Guardian required")
    path = monitor.state_path(path, remote=True)
    try:
        denial = discovery_gate(config, manual=True, network=True)
        if denial is not None:
            monitor.publish(path, {"state": denial})
            return 0
        generation = guardian.stop_generation()
        epoch = guardian.epoch

        def check():
            if discovery_gate(config, manual=True, network=True) is not None:
                raise PermissionError("Remote discovery preference revoked")
            if (guardian.status()["stopped"] or guardian.stop_generation() != generation
                    or guardian.epoch != epoch):
                raise PermissionError("Remote discovery authorization revoked")

        check()
        local = monitor.inspect(repo)
        base = local["base_sha"]
        scope = HOST + REPO + "/master:" + base
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        head = (observe if transport is None else transport)(base, check)
        check()
        if not isinstance(head, str) or not monitor.SHA.fullmatch(head):
            raise ValueError("Invalid remote identity")
        final = monitor.inspect(repo)
        if final["base_sha"] != base:
            raise RuntimeError("Local checkout changed during remote discovery")
        result = {"base_sha": base, "head_sha": head, "dirty": final["dirty"],
                  "update_available": base != head, "network_requested": True,
                  "state": "review_required" if base != head else "up_to_date"}
        # The short publication lease is separate from the consumed network
        # grant. Stop/resume cannot interleave with publication by this controller.
        with guardian.authorized_publication(epoch, (PUBLISH,)):
            check()
            monitor.record_discovery(path.parent, result)
            monitor.publish(path, result)
        return 0
    except (OSError, ValueError, RuntimeError, EOFError, sqlite3.Error):
        monitor.publish(path, {"state": "blocked"})
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--confirm-remote-discovery", action="store_true")
    args = parser.parse_args()
    if os.getuid() == 0 or not args.confirm_remote_discovery:
        parser.error("Explicit normal-user remote discovery confirmation required")
    os.umask(0o077)
    home = Path.home()
    # Fixed production locations, no arbitrary Guardian or destination options.
    security = home / ".local/share/nexus/security"
    config = config_dir()
    path = home / ".local/state/nexus-local-ci/remote-status.json"
    guardian = open_guardian(security, Policy(allowed=frozenset({PUBLISH}),
                                              approval_required=frozenset({ACTION})))
    return discover(args.repo, path, config, guardian, confirmed=True)


if __name__ == "__main__":
    raise SystemExit(main())
