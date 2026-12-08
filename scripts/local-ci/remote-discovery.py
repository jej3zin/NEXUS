#!/usr/bin/env python3
"""Explicit operator-only remote metadata discovery. No fetch or installation."""
import argparse
import multiprocessing
import os
from pathlib import Path
import sqlite3
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "apps/backend")]

import monitor
from update_settings import config_dir, discovery_gate
from nexus.guardian import Decision, Policy
from nexus.guardian_storage import open_guardian

ACTION = "local_update.discover.remote"
PUBLISH = "local_update.discover.publish"
from remote_discovery_transport import HOST, REPO, REF, MAX_BODY, request_json, remote_identity, worker

DEADLINE = 25


def observe(base, check, *, timeout=DEADLINE, target=None):
    if not 0 < timeout <= DEADLINE:
        raise ValueError("Invalid remote timeout")
    check()
    ctx = multiprocessing.get_context("spawn")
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
                if time.monotonic() >= deadline:
                    raise TimeoutError("Remote discovery deadline exceeded")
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
            with guardian.lock:
                if (guardian.status()["stopped"] or guardian.stop_generation() != generation
                        or guardian.epoch != epoch
                        or guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED):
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
