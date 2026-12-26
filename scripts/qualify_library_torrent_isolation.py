#!/usr/bin/env python3
"""R5e R14: separate native worker, outer Guardian relay and live decoys.

Run in a freshly created outer loopback-only namespace. The inner bubblewrap
worker has its own network/PID/user/mount isolation. Its only data channel to
the outer controller is stdin, an anonymous Unix stream socket ending at the
existing download-only relay. No external routes or real data are exercised.
"""
import errno
import hashlib
import json
import os
import re
import select
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from qualify_library_torrent_relay import (
    DATA, PIECES, PIECE_SIZE, TIMEOUT, check_namespace, serve_fixture,
)
from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_acquisition_torrent import parse_fixture
from nexus.library_quarantine_worker import worker_lease
from nexus.library_torrent_relay_guardian import QUALIFY, guarded_native_fixture_relay

HERE = Path(__file__).resolve().parent
META = (b"d4:infod6:lengthi65536e4:name11:fixture.bin12:piece lengthi16384e6:pieces80:"
        + b"".join(hashlib.sha1(piece).digest() for piece in PIECES) + b"ee")
MANIFEST = parse_fixture(META)
DIGEST = hashlib.sha256(DATA).hexdigest()


class Decoys:
    """Bound live synthetic endpoints in the outer namespace; positive controls first."""
    def __init__(self, root):
        self.root = root
        self.stack = ExitStack()
        self.sockets = []

    def new_socket(self, family, kind):
        s = self.stack.enter_context(socket.socket(family, kind))
        s.settimeout(2)
        return s

    def stream(self, family, address):
        s = self.new_socket(family, socket.SOCK_STREAM)
        s.bind(address)
        s.listen(2)
        self.sockets.append(s)
        with socket.socket(family, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(s.getsockname())
            conn, _ = s.accept()
            with conn:
                conn.settimeout(2)
                client.sendall(b"x")
                if conn.recv(1) != b"x":
                    raise RuntimeError("Stream positive control failed")
        return s.getsockname()

    def __enter__(self):
        try:
            self.tcp4 = self.stream(socket.AF_INET, ("127.0.0.1", 0))[1]
            try:
                self.tcp6 = self.stream(socket.AF_INET6, ("::1", 0))[1]
            except OSError as exc:
                if exc.errno not in (errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT,
                                     errno.EADDRNOTAVAIL):
                    raise
                self.tcp6 = None
            self.unix_path = self.stream(socket.AF_UNIX, str(self.root / "outer.sock"))
            self.unix_abstract = self.stream(socket.AF_UNIX, "\0nexus-r14-" + uuid4().hex)
            # getsockname returns bytes for abstract Unix addresses.
            if isinstance(self.unix_abstract, bytes):
                self.unix_abstract = self.unix_abstract.decode("ascii")
            udp = self.new_socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp.bind(("127.0.0.1", 0))
            self.sockets.append(udp)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.sendto(b"x", udp.getsockname())
                if udp.recv(1) != b"x":
                    raise RuntimeError("UDP positive control failed")
            self.udp4 = udp.getsockname()[1]
            self.canary = self.root / "private-canary"
            self.canary.write_text("Synthetic private fixture")
            self.assert_quiet()
            return self
        except BaseException:
            self.stack.close()
            raise

    def __exit__(self, *exc):
        self.stack.close()

    def assert_quiet(self):
        readable, _, _ = select.select(self.sockets, [], [], .15)
        if readable:
            raise AssertionError("Unexpected traffic reached an outer decoy")

    def spec(self):
        return {"outer_netns": os.readlink("/proc/self/ns/net"),
                "tcp4": self.tcp4, "tcp6": self.tcp6, "udp4": self.udp4,
                "unix_path": self.unix_path, "unix_abstract": self.unix_abstract,
                "canary": str(self.canary), "metadata": META.hex(),
                "size": len(DATA), "sha256": DIGEST}


def build_command(destination, spec):
    """Fixed inner sandbox; fail closed, never retry without isolation."""
    return [
        "/usr/bin/bwrap", "--unshare-user", "--unshare-net", "--unshare-pid",
        "--unshare-ipc", "--unshare-uts", "--disable-userns", "--cap-drop", "ALL",
        "--die-with-parent", "--new-session", "--clearenv",
        "--setenv", "PATH", "/usr/bin", "--setenv", "LC_ALL", "C",
        "--setenv", "HOME", "/tmp",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
        "--dir", "/fixture",
        "--ro-bind", str(HERE / "qualify_library_torrent_isolation_worker.py"), "/fixture/worker.py",
        "--ro-bind", str(HERE / "qualify_library_torrent_transport.py"),
        "/fixture/qualify_library_torrent_transport.py",
        "--bind", str(destination), "/destination", "--chdir", "/destination",
        "--", "/usr/bin/python3", "-I", "/fixture/worker.py",
        json.dumps(spec, separators=(",", ":")),
    ]


def validate_report(raw, spec):
    if len(raw) > 4096:
        raise ValueError("Worker report budget")
    report = json.loads(raw)
    expected = {"tcp4": True, "tcp6": spec["tcp6"] is not None, "udp4_probe": True,
                "unix_path": True, "unix_abstract": True, "private_path": True,
                "environment": True, "raw_denied": True, "nested_userns_denied": True,
                "descriptor_inventory": True, "sha256": DIGEST}
    if (type(report) is not dict or set(report) != set(expected) | {"netns"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in expected.items())
            or not isinstance(report["netns"], str)
            or not re.fullmatch(r"net:\[\d+\]", report["netns"])
            or report["netns"] == spec["outer_netns"]):
        raise ValueError("Worker isolation report mismatch")
    return report


def exercise_worker(root, decoys):
    """Trusted qualification controller; the worker cannot access the Guardian DB."""
    destination = root / "destination"
    destination.mkdir(mode=0o700)
    guardian = RuntimeGuardian(root / "guardian.sqlite",
                               Policy(allowed=frozenset({QUALIFY})))
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    a, engine = socket.socketpair()
    b, peer = socket.socketpair()
    errors, threads, requested = [], [], set()
    stop = threading.Event()
    process = None
    spec = decoys.spec()

    def start(function, *args, **kwargs):
        def run():
            try:
                function(*args, **kwargs)
            except Exception as exc:
                errors.append((function.__name__, exc))
        t = threading.Thread(target=run, daemon=True)
        threads.append(t)
        t.start()

    try:
        start(serve_fixture, b, MANIFEST.info_hash, requested)
        start(guarded_native_fixture_relay, guardian, fd, engine, peer,
              info_hash=MANIFEST.info_hash, piece_lengths=tuple(map(len, PIECES)),
              cancelled=stop.is_set, timeout_seconds=TIMEOUT)
        # Only fd 0 carries bidirectional wire bytes. stdout/stderr are pipes.
        # No connected host TCP/UDP, namespace FD, DB FD or arbitrary fd inherited.
        process = subprocess.Popen(build_command(destination, spec), stdin=a,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   close_fds=True, env={"PATH": "/usr/bin", "LC_ALL": "C",
                                                        "NEXUS_ISOLATION_SENTINEL": "synthetic"})
        a.close()
        out, err = process.communicate(timeout=45)
        if process.returncode:
            raise RuntimeError(f"Isolated worker failed ({process.returncode}): "
                               + err[-4096:].decode(errors="replace"))
        report = validate_report(out, spec)
        for t in threads:
            t.join(3)
        if any(t.is_alive() for t in threads) or errors:
            raise RuntimeError(f"Outer relay teardown: {errors}")
        if requested != set(range(len(PIECES))):
            raise AssertionError("Synthetic relay did not serve every piece")
        if (destination / "fixture.bin").read_bytes() != DATA:
            raise AssertionError("Outer exact-byte verification failed")
        decoys.assert_quiet()
        if not guardian.audit(action=QUALIFY, decision="allow"):
            raise AssertionError("Outer Guardian authorization not audited")
        with worker_lease(fd):
            pass
        return report
    finally:
        stop.set()
        try:
            if process is not None and process.poll() is None:
                process.kill()
                process.communicate(timeout=5)
        finally:
            for s in (a, b, engine, peer):
                s.close()
            for t in threads:
                t.join(2)
            os.close(fd)


def main():
    check_namespace()
    with tempfile.TemporaryDirectory(prefix="nexus-r14-") as tmp:
        root = Path(tmp)
        with Decoys(root) as decoys:
            print("PASS: outer TCP, UDP and Unix decoy positive controls", flush=True)
            report = exercise_worker(root, decoys)
            print("PASS: inner network namespace, capabilities and inherited descriptors")
            print("PASS: TCP/UDP and filesystem/abstract Unix outer decoys untouched")
            print("IPv6 outer TCP check:", "PASS" if report["tcp6"] else "UNAVAILABLE")
            print("PASS: private path, environment, raw sockets and nested userns denied")
            print("PASS: native transfer through outer Guardian and independent relay")
            print("SHA-256:", report["sha256"])
            print("NOTE: isolated synthetic topology only; public network broker and production job binding not qualified")
            print("=== R5e R14 NATIVE ISOLATION PASS ===")


if __name__ == "__main__":
    main()
