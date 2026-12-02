"""Internal subprocess supervision for trusted validation launchers.

Process-group cleanup is best effort; it does not establish sandbox containment.
Captured output is untrusted bytes, not instructions or proof of test success.
"""
from dataclasses import dataclass
import os
import selectors
import signal
import subprocess
from time import monotonic

MAX_LOG_BYTES = 64 * 1024


@dataclass(frozen=True)
class ProcessReport:
    outcome: str
    returncode: int | None = None
    output: bytes = b""
    truncated: bool = False


def _supervise(argv, *, timeout, authorize, cancelled=lambda: False):
    """Launch a trusted command, drain output, and poll for authorization loss."""
    authorize()
    if cancelled():
        return ProcessReport("cancelled")
    deadline = monotonic() + timeout
    try:
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   env={"PATH": "/usr/bin:/bin"}, cwd="/",
                                   start_new_session=True, close_fds=True)
    except OSError:
        return ProcessReport("unavailable")
    output = bytearray()
    truncated = False
    outcome = None
    next_authorization = monotonic()
    try:
        with selectors.DefaultSelector() as selector:
            os.set_blocking(process.stdout.fileno(), False)
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                now = monotonic()
                if cancelled():
                    outcome = "cancelled"
                    break
                if now >= deadline:
                    outcome = "timeout"
                    break
                if now >= next_authorization:
                    try:
                        authorize()
                    except PermissionError:
                        outcome = "cancelled"
                        break
                    next_authorization = now + 0.5
                for key, _ in selector.select(min(0.1, deadline - now)):
                    try:
                        chunk = os.read(key.fd, 8192)
                    except BlockingIOError:
                        continue
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    remaining = MAX_LOG_BYTES - len(output)
                    output.extend(chunk[:remaining])
                    truncated |= len(chunk) > remaining
                code = process.poll()
                if code is not None and not selector.get_map():
                    try:
                        authorize()
                    except PermissionError:
                        outcome = "cancelled"
                    else:
                        outcome = "passed" if code == 0 else "failed"
                    break
    finally:
        # Only signal a group whose leader is still a live child. Bubblewrap's
        # PID namespace teardown must also be independently verified.
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.stdout.close()
        process.wait(timeout=5)
    return ProcessReport(outcome, process.returncode, bytes(output), truncated)
