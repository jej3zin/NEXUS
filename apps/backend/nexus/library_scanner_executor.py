"""Internal qualification runner; normal operation stays disabled pending acceptance."""
import fcntl
import hashlib
import os
import re
import selectors
import subprocess
import stat
from threading import Lock
from time import monotonic
from uuid import uuid4

from .library_scanner_contract import Evidence, Verdict
from .library_scanner_admission import admission, AdmissionUnavailable
from .library_scanner_limits import ScannerLimits
from .library_scanner_runner import build_isolated_command, build_pinned_command
from .library_scanner_signatures import snapshot_signatures, verify_metadata
from .library_scanner_transport import transport_payload

_LIMITS = ScannerLimits()
_MAX_OUTPUT = 64 * 1024
_GATE = Lock()
_SEALS = None
if all(hasattr(fcntl, name) for name in ("F_GET_SEALS", "F_SEAL_WRITE", "F_SEAL_GROW", "F_SEAL_SHRINK", "F_SEAL_SEAL")):
    _SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL


def unavailable_evidence(*, sha256, size, policy_id):
    return Evidence(Verdict.UNAVAILABLE, sha256, size, "clamav", "unverified", "unverified", policy_id)


def execute(fd, *, sha256, size, policy_id, cancelled):
    """Default adapter: no execution before integrated qualification."""
    if cancelled():
        return Evidence(Verdict.INTERRUPTED, sha256, size, "clamav", "unverified", "unverified", policy_id)
    return unavailable_evidence(sha256=sha256, size=size, policy_id=policy_id)


def _environment():
    runtime = f"/run/user/{os.getuid()}"
    return {"PATH": "/usr/bin", "LC_ALL": "C", "XDG_RUNTIME_DIR": runtime,
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus"}


def _stop_unit(unit):
    # Only our generated service name can reach systemctl.
    if not re.fullmatch(r"nexus-scan-[0-9a-f]{32}\.service", unit):
        raise ValueError("Invalid unit name")
    try:
        result = subprocess.run(
            ["/usr/bin/systemctl", "--user", "stop", unit],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=_environment(), timeout=8, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class CleanupUnconfirmed(RuntimeError):
    """Retain admission marker until an operator reconciles this unit."""


def _unit_inactive(unit):
    """Require a positive manager response, not merely a missing launcher."""
    if not re.fullmatch(r"nexus-scan-[0-9a-f]{32}\.service", unit):
        raise ValueError("Invalid unit name")
    try:
        result = subprocess.run(
            ["/usr/bin/systemctl", "--user", "show", unit,
             "-p", "LoadState", "-p", "ActiveState", "-p", "MainPID", "-p", "ControlGroup"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=_environment(), timeout=3, check=False)
        props = dict(line.split("=", 1) for line in
                     result.stdout.decode("utf-8").splitlines() if "=" in line)
        if props.get("LoadState") == "not-found":
            return props.get("ActiveState") == "inactive" and props.get("MainPID") == "0" and not props.get("ControlGroup")
        if result.returncode != 0 or props.get("ActiveState") not in ("inactive", "failed") or props.get("MainPID") != "0":
            return False
        group = props.get("ControlGroup")
        if not group:
            return True
        # Only inspect the exact service cgroup; never terminate foreign units.
        if not group.startswith("/user.slice/") or not group.endswith("/" + unit) or ".." in group.split("/"):
            return False
        try:
            with open("/sys/fs/cgroup" + group + "/cgroup.events", "r", encoding="ascii") as events:
                return "populated 0" in events.read(4096).splitlines()
        except FileNotFoundError:
            return not os.path.exists("/sys/fs/cgroup" + group)
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError):
        return False



def _run(unit, fd, cancelled, *, timeout_seconds, command=None):
    """Bound output and wall time; service runtime also bounded by systemd."""
    deadline = monotonic() + timeout_seconds
    output = bytearray()
    process = subprocess.Popen(
        command if command is not None else build_isolated_command(_LIMITS, unit), stdin=fd,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=_environment(), close_fds=True, cwd="/",
    )
    finished = False
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                if cancelled():
                    raise InterruptedError("Scan cancelled")
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("Scan deadline exceeded")
                if not selector.get_map():
                    try:
                        code = process.wait(timeout=min(0.1, remaining))
                    except subprocess.TimeoutExpired:
                        continue
                    if cancelled():
                        raise InterruptedError("Scan cancelled")
                    if not _unit_inactive(unit):
                        raise RuntimeError("Scanner completion not confirmed")
                    finished = True
                    return code, bytes(output)
                for key, _ in selector.select(min(0.1, remaining)):
                    chunk = os.read(key.fd, 4096)
                    if not chunk:
                        selector.unregister(key.fileobj)
                    else:
                        output.extend(chunk)
                        if len(output) > _MAX_OUTPUT:
                            raise RuntimeError("Scanner output budget exceeded")
    finally:
        if not finished:
            # Stop the launcher before requesting stop, to reduce late creation
            # risk. RuntimeMaxSec remains the independent fallback if D-Bus fails.
            try:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=2)
            except (OSError, subprocess.SubprocessError) as exc:
                raise CleanupUnconfirmed("Scanner launcher cleanup not confirmed") from exc
            finally:
                try:
                    if not _stop_unit(unit) or not _unit_inactive(unit):
                        raise CleanupUnconfirmed("Scanner unit cleanup not confirmed")
                finally:
                    process.stdout.close()
        else:
            process.stdout.close()


def _interpret(code, output):
    """No CLEAN evidence until coverage and signature identity are qualified."""
    text = output.decode("utf-8", errors="replace")
    version = re.search(r"(?m)^Engine version: ([0-9]+(?:\.[0-9]+){1,3})\s*$", text)
    engine = version.group(1) if version else "unverified"
    if not version or not re.search(r"(?m)^Known viruses: [1-9][0-9]*\s*$", text):
        return Verdict.ERROR, engine
    if code == 1 and re.search(r"(?m)^stdin: [^\r\n]+ FOUND\s*$", text):
        # Limits/encrypted content and other heuristics are not malware proof.
        if re.search(r"(?m)^stdin: (?:Heuristics\.|PUA\.)", text):
            return Verdict.SUSPICIOUS, engine
        if re.search(r"(?m)^Infected files: [1-9][0-9]*\s*$", text):
            return Verdict.DETECTED, engine
    if (code == 0 and re.search(r"(?m)^stdin: OK\s*$", text)
            and re.search(r"(?m)^Infected files: 0\s*$", text)
            and re.search(r"(?m)^Scanned files: [1-9][0-9]*\s*$", text)):
        return Verdict.SUSPICIOUS, engine
    return Verdict.ERROR, engine


def execute_signature_candidate(fd, *, sha256, size, policy_id, cancelled):
    """New pinned-signature qualification path; still no CLEAN or activation."""
    return _execute_candidate(fd, sha256=sha256, size=size, policy_id=policy_id,
                              cancelled=cancelled, qualify_signatures=True)


def execute_candidate(fd, *, sha256, size, policy_id, cancelled):
    """Legacy qualification baseline, not an activated adapter."""
    return _execute_candidate(fd, sha256=sha256, size=size, policy_id=policy_id,
                              cancelled=cancelled, qualify_signatures=False)


def _execute_candidate(fd, *, sha256, size, policy_id, cancelled, qualify_signatures):
    """Qualification-only adapter for a trusted Guardian workflow.

    No public endpoint, activation or release permission. Enforce sealed input
    and per-user admission for cooperating NEXUS processes.
    """
    def evidence(verdict, version="unverified", signatures="unverified"):
        return Evidence(verdict, sha256, size, "clamav", version, signatures, policy_id)

    if cancelled():
        return evidence(Verdict.INTERRUPTED)
    if (type(size) is not int or not 0 <= size <= _LIMITS.max_file_bytes
            or not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256)):
        return evidence(Verdict.ERROR)
    if _SEALS is None:
        return evidence(Verdict.UNAVAILABLE)
    if not _GATE.acquire(blocking=False):
        return evidence(Verdict.UNAVAILABLE)
    stream = None
    try:
        if os.getuid() == 0 or fcntl.fcntl(fd, fcntl.F_GET_SEALS) & _SEALS != _SEALS:
            return evidence(Verdict.ERROR)
        # Reopen a private read-only descriptor with its own offset.
        stream = os.open(f"/proc/self/fd/{fd}", os.O_RDONLY | os.O_CLOEXEC)
        info = os.fstat(stream)
        if not stat.S_ISREG(info.st_mode) or info.st_size != size:
            return evidence(Verdict.ERROR)
        digest = hashlib.sha256()
        offset = 0
        while offset < size:
            if cancelled():
                return evidence(Verdict.INTERRUPTED)
            chunk = os.pread(stream, min(1024 * 1024, size - offset), offset)
            if not chunk:
                return evidence(Verdict.ERROR)
            digest.update(chunk)
            offset += len(chunk)
        if digest.hexdigest() != sha256:
            return evidence(Verdict.ERROR)
        if cancelled():
            return evidence(Verdict.INTERRUPTED)
        signatures = "unverified"
        with admission() as lease:
            def run_admitted(command_factory=None, *, input_fd=stream):
                if cancelled():
                    raise InterruptedError("Scanner cancelled")
                unit = f"nexus-scan-{uuid4().hex}.service"
                kwargs = {}
                if command_factory is not None:
                    kwargs["command"] = command_factory(unit)
                lease.begin(unit)
                try:
                    result = _run(unit, input_fd, cancelled,
                                  timeout_seconds=_LIMITS.timeout_seconds + 10, **kwargs)
                except CleanupUnconfirmed:
                    raise
                except Exception:
                    lease.complete()
                    raise
                else:
                    lease.complete()
                    return result

            if qualify_signatures:
                with snapshot_signatures(cancelled) as snapshot:
                    with transport_payload(snapshot, cancelled) as payload:
                        code, output = run_admitted(lambda unit: build_pinned_command(
                            _LIMITS, unit, snapshot, verify=True), input_fd=payload)
                    signatures = verify_metadata(code, output, snapshot)
                    with transport_payload(snapshot, cancelled, source_fd=stream,
                                           size=size) as payload:
                        code, output = run_admitted(lambda unit: build_pinned_command(
                            _LIMITS, unit, snapshot, input_size=size,
                            input_digest=sha256), input_fd=payload)
            else:
                code, output = run_admitted()
        if cancelled():
            return evidence(Verdict.INTERRUPTED)
        verdict, version = _interpret(code, output)
        return evidence(verdict, version, signatures)
    except InterruptedError:
        return evidence(Verdict.INTERRUPTED)
    except (FileNotFoundError, AdmissionUnavailable):
        return evidence(Verdict.UNAVAILABLE)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        return evidence(Verdict.ERROR)
    finally:
        if stream is not None:
            os.close(stream)
        _GATE.release()
