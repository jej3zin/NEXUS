#!/usr/bin/env python3
"""Trusted host launcher for the G6 pilot only; never run from unreviewed code."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

import managed_services as services
from release_integrity import verify_release


def launch_plan(root, release_sha, model_digest, run_id):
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
    return ["/usr/bin/systemd-run", "--user", "--pty", "--wait",
            "--unit=nexus-endurance-supervisor-"+run_id+".service",
            "--property=Type=exec", "--property=RuntimeMaxSec=1200",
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--release", required=True)
    parser.add_argument("--model-store-digest", required=True)
    args = parser.parse_args(argv)
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    if os.environ.get("NEXUS_SESSION_MODE") == "private":
        raise PermissionError("Private session cannot launch managed G6")
    root = Path.home()/".local/share/nexus/managed"
    command = launch_plan(root, args.release, args.model_store_digest, uuid4().hex)
    return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
