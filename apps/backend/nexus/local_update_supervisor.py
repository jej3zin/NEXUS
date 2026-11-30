"""Trusted controller primitive. Not exposed to HTTP or model tools."""
import os
from pathlib import Path
import signal
import subprocess
import time

from nexus.local_update_guardian import require_validation, require_running
from nexus.local_update_policy import Candidate


def supervise(guardian, candidate: Candidate, approval: str, argv: tuple[str, ...],
              *, timeout: float = 7200) -> int:
    """Caller must supply a trusted, installed executor command, never candidate argv."""
    generation = guardian.stop_generation()
    require_validation(guardian, candidate, approval)
    require_running(guardian)
    if guardian.stop_generation() != generation:
        raise PermissionError("Guardian authorization revoked")
    process = subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL)
    deadline = time.monotonic() + timeout
    try:
        while True:
            require_running(guardian)
            if guardian.stop_generation() != generation:
                raise PermissionError("Guardian authorization revoked")
            if time.monotonic() >= deadline:
                raise TimeoutError("Validation deadline exceeded")
            code = process.poll()
            if code is not None:
                require_running(guardian)
                if guardian.stop_generation() != generation:
                    raise PermissionError("Guardian authorization revoked")
                return code
            time.sleep(0.2)
    finally:
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()


def supervise_unit(guardian, candidate: Candidate, approval: str, argv: tuple[str, ...],
                   *, timeout: int = 7200, on_unit=None) -> int:
    """Run the entire trusted executor under one named transient user service."""
    from uuid import uuid4

    if not 1 <= timeout <= 7200:
        raise ValueError("Invalid validation timeout")
    generation = guardian.stop_generation()
    require_validation(guardian, candidate, approval)

    def check():
        require_running(guardian)
        if guardian.stop_generation() != generation:
            raise PermissionError("Guardian authorization revoked")

    unit = f"nexus-validation-{uuid4().hex}.service"
    if on_unit is not None:
        on_unit(unit)
    check()
    deadline = time.monotonic() + timeout
    try:
        subprocess.run([
            "systemd-run", "--user", "--unit=" + unit,
            "--property=Type=exec", "--property=RemainAfterExit=yes",
            "--property=KillMode=control-group", "--property=TimeoutStopSec=5s",
            "--property=MemoryMax=4G", "--property=CPUQuota=200%",
            "--property=TasksMax=128", "--property=LimitCORE=0",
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
                "systemctl", "--user", "show", unit,
                "--property=ActiveState,SubState,Result,ExecMainStatus",
            ], check=True, capture_output=True, text=True, timeout=10)
            fields = dict(line.split("=", 1) for line in status.stdout.splitlines() if "=" in line)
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
        subprocess.run(["systemctl", "--user", "stop", unit], check=True,
                       timeout=20, stdin=subprocess.DEVNULL)
