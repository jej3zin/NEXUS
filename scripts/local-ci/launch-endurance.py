#!/usr/bin/env python3
"""Trusted host launcher for fixed G6 modes; never run from unreviewed code."""
import argparse
import json
import os
import socket
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

import managed_services as services
from release_integrity import verify_release


SUPERVISOR_BUDGETS = {"pilot": 1200, "8h": 36300, "72h": 324300}


def launch_plan(root, release_sha, model_digest, run_id, *, mode="pilot", approval_peer=None):
    if mode not in SUPERVISOR_BUDGETS:
        raise ValueError("Invalid G6 mode")
    if approval_peer is None and mode != "pilot":
        raise PermissionError("Long G6 mode requires detached authorization")
    if approval_peer is not None and (type(approval_peer) is not int or approval_peer <= 1):
        raise ValueError("Invalid G6 approval peer")
    if (not re.fullmatch(r"[0-9a-f]{40}", release_sha)
            or not re.fullmatch(r"[0-9a-f]{64}", model_digest)
            or not re.fullmatch(r"[0-9a-f]{32}", run_id)):
        raise ValueError("Invalid pilot identity")
    root = services.private(root, True)
    if root.resolve(strict=True) != root or root.name != "managed":
        raise PermissionError("Canonical managed root required")
    selected, foundation = services.selected_state(root)
    if selected != release_sha:
        raise PermissionError("Selected release changed")
    release = services.private(services.private(root/"releases", True)/selected, True)
    with services.private(release/"approved-release").open("rb") as stream:
        if stream.read(42) != (selected+"\n").encode("ascii"):
            raise PermissionError("Release approval mismatch")
    with services.private(release/"release-format").open("rb") as stream:
        if stream.read(64) != b"nexus-local-release-v1\n":
            raise PermissionError("Portable release required")
    approval = services.private(services.private(root/"approvals", True)/(selected+".sha256"))
    with approval.open("rb") as stream:
        raw = stream.read(66)
    if not re.fullmatch(rb"[0-9a-f]{64}\n", raw):
        raise PermissionError("Invalid release digest")
    digest = raw[:-1].decode("ascii")
    security = root.parent/"security"
    generation = services.security_generation(security)
    verify_release(release, digest)
    endurance = services.private(root/"endurance", True)
    models = services.private(endurance/"models", True)
    for name in ("ledger", "runs"):
        services.private(endurance/name, True)
    verify_release(models, model_digest)
    python = release/"runtime/python/bin/python3.12"
    backend = release/"apps/backend"
    controller = backend/"nexus/developer_endurance_controller.py"
    if not python.is_file() or not os.access(python, os.X_OK) or not controller.is_file():
        raise FileNotFoundError("Packaged G6 controller unavailable")
    if (services.selected_state(root)[0] != selected
            or services.security_generation(security) != generation):
        raise PermissionError("Pilot authorization context changed")
    # Fixed Python source; the backend path is a separate argument. No
    # user-supplied command, shell, approval token, or arbitrary environment.
    bootstrap = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
                 "from nexus.developer_endurance_controller import main; "
                 "raise SystemExit(main())")
    home = str(Path.home())
    transport = (["--pty", "--wait"] if approval_peer is None else [
        "--property=StandardInput=null", "--property=StandardOutput=journal",
        "--property=StandardError=journal"])
    command = ["/usr/bin/systemd-run", "--user", *transport,
            "--unit=nexus-endurance-supervisor-"+run_id+".service",
            "--property=Type=exec", "--property=RuntimeMaxSec="+str(SUPERVISOR_BUDGETS[mode]),
            "--property=TimeoutStopSec=30s", "--property=KillMode=control-group",
            "--property=Restart=no", "--property=UMask=0077",
            "--property=NoNewPrivileges=yes", "--",
            "/usr/bin/env", "-i", "HOME="+home, "PATH=/usr/bin",
            "LANG=C.UTF-8", "XDG_RUNTIME_DIR=/run/user/"+str(os.getuid()),
            "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/"+str(os.getuid())+"/bus",
            "XDG_DATA_HOME="+str(foundation.parents[1]),
            "NEXUS_MANAGED_RELEASE="+selected, "NEXUS_GUARDIAN_ROOT="+str(security),
            "NEXUS_SESSION_MODE=offline", "OLLAMA_NO_CLOUD=1",
            str(python), "-I", "-B", "-c", bootstrap, str(backend),
            "--run-id", run_id, "--release", selected,
            "--release-digest", digest, "--model-store-digest", model_digest]
    if approval_peer is not None:
        command.extend(("--mode", mode, "--approval-peer", str(approval_peer)))
    return command


def supervisor_pid(run_id):
    unit = "nexus-endurance-supervisor-"+run_id+".service"
    raw = subprocess.run(["/usr/bin/systemctl", "--user", "show", unit,
                          "--property=Id,LoadState,ActiveState,MainPID"],
                         capture_output=True, text=True, check=True, timeout=10).stdout
    fields = {}
    for line in raw.splitlines():
        key, sep, value = line.partition("=")
        if not sep or key in fields:
            raise ValueError("Invalid G6 supervisor observation")
        fields[key] = value
    if (set(fields) != {"Id", "LoadState", "ActiveState", "MainPID"}
            or fields["Id"] != unit or fields["LoadState"] != "loaded"
            or fields["ActiveState"] != "active"
            or not re.fullmatch(r"[1-9][0-9]*", fields["MainPID"])
            or int(fields["MainPID"]) <= 1):
        raise PermissionError("Detached G6 supervisor unavailable")
    return int(fields["MainPID"])


def launch_detached(root, args, run_id):
    command = launch_plan(root, args.release, args.model_store_digest, run_id,
                          mode=args.mode, approval_peer=os.getpid())
    # Import only after verifying the selected package, not the worktree.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root/"releases"/args.release/"apps/backend"))
    from nexus.developer_endurance import EndurancePlan
    from nexus.developer_endurance_confirmation import (
        ANSWERS, REVIEW_TIMEOUT, address, review_document, review_from_supervisor)
    plan = EndurancePlan(args.release, command[command.index("--release-digest")+1],
                         args.model_store_digest, args.mode)
    expected = review_document(plan, run_id)
    from nexus.developer_endurance_ledger import require_prior_pilot, require_pretest
    # Early read-only check avoids starting an ineligible unit. The trusted
    # supervisor repeats both checks under managed admission.
    require_prior_pilot(root, plan)
    require_pretest(root, plan)

    def confirm(document):
        print(json.dumps(document, sort_keys=True, ensure_ascii=True), flush=True)
        print("G6 isolado; o chat local poderá ficar indisponível durante todo o ensaio.")
        print("Não autoriza instalação, merge, outro ensaio ou alteração de código.")
        answer = ANSWERS[args.mode]
        return input("Digite "+answer+" para autorizar somente esta execução: ") == answer

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.settimeout(REVIEW_TIMEOUT)
        listener.bind(address(run_id))
        listener.listen(1)
        subprocess.run(command, check=True, timeout=20)
        conn, _ = listener.accept()
        with conn:
            approved = review_from_supervisor(conn, expected, supervisor_pid(run_id), confirm=confirm)
    if not approved:
        print("G6: autorização recusada", flush=True)
        return 1
    print("G6: autorização transmitida; aguarde evidência no ledger, não é confirmação de início ou sucesso.", flush=True)
    print("RUN_ID:", run_id, flush=True)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--release", required=True)
    parser.add_argument("--model-store-digest", required=True)
    parser.add_argument("--mode", choices=tuple(SUPERVISOR_BUDGETS), default="pilot")
    parser.add_argument("--detached", action="store_true")
    args = parser.parse_args(argv)
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    if os.environ.get("NEXUS_SESSION_MODE") == "private":
        raise PermissionError("Private session cannot launch managed G6")
    root = Path.home()/".local/share/nexus/managed"
    run_id = uuid4().hex
    if args.detached:
        return launch_detached(root, args, run_id)
    command = launch_plan(root, args.release, args.model_store_digest, run_id, mode=args.mode)
    return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
