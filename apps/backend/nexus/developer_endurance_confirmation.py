"""One-shot local G6 confirmation; not an approval token or public API.

The human remains in the verified launcher terminal. The dedicated systemd
supervisor checks the peer process and consumes Guardian approval itself.
The abstract Unix socket is closed before inference and never persisted.
Linux same-user processes are within the host operator trust boundary.
"""
import hashlib
import json
import os
import re
import socket
import struct

from nexus.developer_endurance import EndurancePlan

MAX_FRAME = 4096
REVIEW_TIMEOUT = 120
ANSWERS = {"pilot": "PILOTO", "8h": "PRETESTE-8H", "72h": "ENSAIO-72H"}


def review_document(plan, run_id):
    if type(plan) is not EndurancePlan or re.fullmatch(r"[0-9a-f]{32}", run_id) is None:
        raise ValueError("Invalid G6 review identity")
    return {
        "run_id": run_id, "release_sha": plan.release_sha,
        "release_digest": plan.release_digest,
        "model_store_digest": plan.model_store_digest, "mode": plan.mode,
        "minimum_seconds": plan.minimum_seconds, "minimum_rounds": plan.minimum_rounds,
        "timeout_seconds": plan.timeout_seconds, "scope": plan.scope(),
        "sleep_inhibition": "sleep:handle-lid-switch (temporary block)",
        "integration_allowed": False,
    }


def address(run_id):
    if type(run_id) is not str or re.fullmatch(r"[0-9a-f]{32}", run_id) is None:
        raise ValueError("Invalid G6 socket identity")
    return "\0nexus-g6-" + str(os.getuid()) + "-" + run_id


def frame(document):
    raw = json.dumps(document, sort_keys=True, ensure_ascii=True,
                     separators=(",", ":"), allow_nan=False).encode("ascii")
    if not 0 < len(raw) < MAX_FRAME:
        raise ValueError("Invalid G6 review size")
    return raw


def read_frame(sock):
    result = bytearray()
    while len(result) < MAX_FRAME:
        part = sock.recv(min(1024, MAX_FRAME-len(result)))
        if not part:
            raise PermissionError("G6 confirmation channel closed")
        result.extend(part)
        if b"\n" in result:
            if result.count(b"\n") != 1 or result[-1:] != b"\n":
                raise ValueError("Invalid G6 confirmation framing")
            return bytes(result[:-1])
    raise ValueError("G6 confirmation frame too large")


def peer(sock, expected_pid):
    if type(expected_pid) is not int or expected_pid <= 1:
        raise ValueError("Invalid G6 approval peer")
    size = struct.calcsize("3i")
    pid, uid, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, size))
    if pid != expected_pid or uid != os.getuid():
        raise PermissionError("G6 approval peer mismatch")


def require_peer_terminal(pid):
    # Opening the descriptor only for isatty; never read from the terminal.
    for number in (0, 1):
        fd = os.open(f"/proc/{pid}/fd/{number}", os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
        try:
            if not os.isatty(fd):
                raise PermissionError("G6 approval peer has no interactive terminal")
        finally:
            os.close(fd)


def response(raw, approved):
    return b"APPROVE:" + hashlib.sha256(raw).hexdigest().encode("ascii") if approved is True else b"DECLINE"


def confirm_from_launcher(document, launcher_pid):
    raw = frame(document)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(REVIEW_TIMEOUT)
        sock.connect(address(document["run_id"]))
        peer(sock, launcher_pid)
        require_peer_terminal(launcher_pid)
        sock.sendall(raw + b"\n")
        return read_frame(sock) == response(raw, True)


def review_from_supervisor(sock, expected, supervisor_pid, *, confirm):
    sock.settimeout(REVIEW_TIMEOUT)
    peer(sock, supervisor_pid)
    raw = read_frame(sock)
    if raw != frame(expected):
        raise PermissionError("G6 detached review does not match exact plan")
    approved = confirm(expected) is True
    sock.sendall(response(raw, approved) + b"\n")
    return approved
