"""Trusted controller primitive. Not exposed to HTTP or model tools."""
import os
from pathlib import Path
import signal
import subprocess
import time

from nexus.guardian import Decision
from nexus.local_update_guardian import ACTION, require_validation, require_running
from nexus.local_update_policy import Candidate


def supervise_unit(guardian, candidate: Candidate, approval: str, argv: tuple[str, ...],
                   *, timeout: int = 7200, on_unit=None, check_admission=None) -> int:
    """Run the entire trusted executor under one named transient user service."""
    from uuid import uuid4

    if type(timeout) is not int or not 1 <= timeout <= 7200:
        raise ValueError("Invalid validation timeout")
    if not guardian.shared_control:
        raise PermissionError("Independent Guardian required")
    if check_admission is not None:
        check_admission()
    generation = guardian.stop_generation()
    epoch = guardian.epoch
    require_validation(guardian, candidate, approval)

    def check():
        if check_admission is not None:
            check_admission()
        with guardian.lock:
            require_running(guardian)
            if (guardian.stop_generation() != generation or guardian.epoch != epoch
                    or guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED):
                raise PermissionError("Guardian authorization revoked")

    unit = f"nexus-validation-{uuid4().hex}.service"
    if on_unit is not None:
        on_unit(unit)
    check()
    deadline = time.monotonic() + timeout
    try:
        subprocess.run([
            "/usr/bin/systemd-run", "--user", "--unit=" + unit,
            "--property=Type=exec", "--property=RemainAfterExit=yes",
            "--property=KillMode=control-group", "--property=TimeoutStopSec=5s",
            "--property=MemoryMax=4G", "--property=CPUQuota=200%",
            # Bound the whole validation tree, including Xvfb/WebKit threads.
            "--property=TasksMax=256", "--property=LimitCORE=0",
            "--property=LimitFSIZE=1G", "--property=LimitNOFILE=1024",
            "--property=RuntimeMaxSec=" + str(timeout),
            "--property=UMask=0077", "--property=NoNewPrivileges=yes",
            "--property=StandardOutput=journal", "--property=StandardError=journal",
            "--", *argv, "--service-unit", unit,
        ], check=True, timeout=30, stdin=subprocess.DEVNULL)
        while True:
            check()
            if time.monotonic() >= deadline:
                raise TimeoutError("Validation deadline exceeded")
            status = subprocess.run([
                "/usr/bin/systemctl", "--user", "show", unit,
                "--property=ActiveState,SubState,Result,ExecMainStatus",
            ], check=True, capture_output=True, text=True, timeout=10)
            # A blocking systemctl poll may outlive the permission or deadline.
            check()
            if time.monotonic() >= deadline:
                raise TimeoutError("Validation deadline exceeded")
            fields = {}
            for line in status.stdout.splitlines():
                if "=" in line:
                    key, value = line.split("=", 1)
                    if key in fields:
                        raise RuntimeError("Ambiguous validation service state")
                    fields[key] = value
            if fields.get("ActiveState") in {"failed", "inactive"}:
                return 1
            if fields.get("ActiveState") == "active" and fields.get("SubState") == "exited":
                check()
                return 0 if fields.get("Result") == "success" and fields.get("ExecMainStatus") == "0" else 1
            if fields.get("ActiveState") not in {"active", "activating", "reloading"}:
                raise RuntimeError("Unexpected validation service state")
            time.sleep(0.2)
    finally:
        # Kill all service descendants, not merely the systemd-run client.
        subprocess.run(["/usr/bin/systemctl", "--user", "stop", unit], check=True,
                       timeout=20, stdin=subprocess.DEVNULL)
