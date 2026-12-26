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
import stat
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
from nexus.library_inventory import _mount_id
from nexus.library_scanner_input import object_stamp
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
    if "resume_size" in spec:
        expected["rechecked_pieces"] = spec["resume_size"] // len(PIECES[0])
    if (type(report) is not dict or set(report) != set(expected) | {"netns"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in expected.items())
            or not isinstance(report["netns"], str)
            or not re.fullmatch(r"net:\[\d+\]", report["netns"])
            or report["netns"] == spec["outer_netns"]):
        raise ValueError("Worker isolation report mismatch")
    return report


def _bounded_report(process, cancelled, timeout=45, progress=None):
    """Read finite reporting pipes; poll cancellation while the process runs."""
    buffers = {process.stdout: bytearray(), process.stderr: bytearray()}
    pending = set(buffers)
    deadline = time.monotonic()+timeout
    while pending or process.poll() is None:
        if cancelled():
            raise InterruptedError("Isolated worker cancelled")
        if time.monotonic() >= deadline:
            raise TimeoutError("Isolated worker deadline")
        if progress is not None:
            progress()
        if cancelled():
            raise InterruptedError("Isolated worker cancelled")
        if not pending:
            time.sleep(.05)
            continue
        readable,_,_ = select.select(list(pending),[],[],.05)
        for stream in readable:
            chunk = os.read(stream.fileno(),4096)
            if not chunk:
                pending.remove(stream)
                continue
            buffers[stream].extend(chunk)
            if len(buffers[stream]) > 16384:
                raise ValueError("Isolated worker output budget")
    return bytes(buffers[process.stdout]),bytes(buffers[process.stderr])


def _read_worker_output(directory):
    """Read after process/relay teardown, pin exact regular private object first."""
    flags = os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC
    name = "fixture.bin"
    pin = os.open(name,flags,dir_fd=directory)
    try:
        info = os.fstat(pin)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_nlink != 1 or info.st_size != len(DATA)
                or info.st_dev != os.fstat(directory).st_dev
                or _mount_id(pin) != _mount_id(directory)):
            raise PermissionError("Invalid native worker output object")
        fd = os.open(f"/proc/self/fd/{pin}",os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
        try:
            if object_stamp(os.fstat(fd)) != object_stamp(info):
                raise PermissionError("Native worker output replaced")
            data = os.pread(fd,len(DATA)+1,0)
            if (data != DATA or object_stamp(os.fstat(fd)) != object_stamp(info)
                    or object_stamp(os.stat(name,dir_fd=directory,follow_symlinks=False)) != object_stamp(info)):
                raise PermissionError("Native worker exact output mismatch")
            return data
        finally:
            os.close(fd)
    finally:
        os.close(pin)


def exercise_worker(root, decoys, *, bound_relay=None, cancelled=lambda: False, return_data=False,
                    source_runner=serve_fixture, prefix=None, progress=None, on_process=None):
    """Trusted qualification controller; the worker cannot access the Guardian DB."""
    destination = root / "destination"
    destination.mkdir(mode=0o700)
    if prefix is not None:
        if (type(prefix) is not bytes or len(prefix) >= len(DATA)
                or len(prefix) % len(PIECES[0]) or not DATA.startswith(prefix)):
            raise ValueError("Invalid fixture disk seed")
        if prefix:
            with (destination/"fixture.bin").open("xb") as seed:
                seed.write(prefix)
                seed.truncate(len(DATA))
                seed.flush()
                os.fsync(seed.fileno())
    guardian = (RuntimeGuardian(root / "guardian.sqlite",
                               Policy(allowed=frozenset({QUALIFY}))) if bound_relay is None else None)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    dst_fd = os.open(destination,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    a, engine = socket.socketpair()
    b, peer = socket.socketpair()
    errors, threads, requested = [], [], set()
    stop = threading.Event()
    process = None
    spec = decoys.spec()
    if prefix is not None:
        spec.update(resume_size=len(prefix),resume_sha256=hashlib.sha256(prefix).hexdigest())

    def cancelled_worker():
        return stop.is_set() or cancelled()

    def start(function, *args, **kwargs):
        def run():
            try:
                function(*args, **kwargs)
            except BaseException as exc:
                errors.append((getattr(function,"__name__",type(function).__name__),exc))
        t = threading.Thread(target=run, daemon=True)
        threads.append(t)
        t.start()

    try:
        start(source_runner, b, MANIFEST.info_hash, requested)
        if bound_relay is None:
            start(guarded_native_fixture_relay, guardian, fd, engine, peer,
                  info_hash=MANIFEST.info_hash, piece_lengths=tuple(map(len, PIECES)),
                  cancelled=cancelled_worker, timeout_seconds=TIMEOUT)
        else:
            start(bound_relay,engine,peer)
        if cancelled_worker():
            raise InterruptedError("Worker launch cancelled")
        # Only fd 0 carries bidirectional wire bytes. stdout/stderr are pipes.
        # No connected host TCP/UDP, namespace FD, DB FD or arbitrary fd inherited.
        process = subprocess.Popen(build_command(destination, spec), stdin=a,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   close_fds=True, env={"PATH": "/usr/bin", "LC_ALL": "C",
                                                        "NEXUS_ISOLATION_SENTINEL": "synthetic"})
        a.close()
        if on_process is not None:
            # Trusted qualification supervisor only; never exposed to a peer.
            on_process(process)
        out, err = _bounded_report(process,cancelled_worker,progress=progress)
        if cancelled_worker():
            raise InterruptedError("Isolated worker cancelled")
        if process.returncode:
            raise RuntimeError(f"Isolated worker failed ({process.returncode}): "
                               + err[-4096:].decode(errors="replace"))
        report = validate_report(out, spec)
        for t in threads:
            t.join(3)
        if any(t.is_alive() for t in threads) or errors:
            raise RuntimeError(f"Outer relay teardown: {errors}")
        first_missing = len(prefix or b"") // len(PIECES[0])
        if requested != set(range(first_missing,len(PIECES))):
            raise AssertionError("Synthetic relay did not serve every piece")
        data = _read_worker_output(dst_fd)
        decoys.assert_quiet()
        if guardian is not None:
            if not guardian.audit(action=QUALIFY, decision="allow"):
                raise AssertionError("Outer Guardian authorization not audited")
            with worker_lease(fd):
                pass
        if cancelled_worker():
            raise InterruptedError("Worker completion cancelled")
        return (report,data) if return_data else report
    finally:
        stop.set()
        try:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            if process is not None:
                process.stdout.close()
                process.stderr.close()
        finally:
            for s in (a, b, engine, peer):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                s.close()
            for t in threads:
                t.join(3)
            os.close(dst_fd)
            os.close(fd)
            if any(t.is_alive() for t in threads):
                raise RuntimeError("Fixture transport teardown incomplete")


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
