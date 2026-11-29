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
