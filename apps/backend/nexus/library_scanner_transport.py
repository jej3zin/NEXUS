"""Bounded signature transport over the already-qualified service stdin.

The receiver is fixed trusted code, not candidate content. It reconstructs
sealed descriptors inside the service, checks the entire manifest and input
digest, then execs Bubblewrap with inherited read-only data bindings.
"""
import fcntl
import hashlib
import os
import re
import stat
from contextlib import contextmanager
from time import monotonic

from .library_scanner_signatures import NAMES, MAX_TOTAL, MAX_SIGNATURE, SignatureSnapshot

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
MAX_INPUT = 64 * 1024**2


def describe(snapshot):
    if type(snapshot) is not SignatureSnapshot or len(snapshot.versions) != 3:
        raise ValueError("Signature snapshot required")
    expected = []
    for name, version in zip(NAMES, snapshot.versions):
        if not re.fullmatch(r"[1-9][0-9]{0,9}", version):
            raise ValueError("Invalid version")
        expected.extend((name + ".cvd", name + "-" + version + ".cvd.sign"))
    if tuple(name for name, _ in snapshot.bindings) != tuple(expected):
        raise ValueError("Invalid signature bindings")
    if not re.fullmatch(r"[0-9a-f]{64}", snapshot.digest):
        raise ValueError("Invalid signature digest")
    records = []
    total = 0
    seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
    for name, fd in snapshot.bindings:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or
                fcntl.fcntl(fd, fcntl.F_GET_SEALS) & seals != seals):
            raise ValueError("Unsealed signature input")
        size = info.st_size
        if not 0 < size <= (MAX_SIGNATURE if name.endswith(".sign") else MAX_TOTAL):
            raise ValueError("Invalid signature size")
        total += size
        if total > MAX_TOTAL:
            raise ValueError("Signature budget exceeded")
        records.append((name, size))
    return records


@contextmanager
def transport_payload(snapshot, cancelled, *, source_fd=None, size=0):
    """Create an immutable stream of six exact files then candidate bytes."""
    if type(size) is not int or not 0 <= size <= MAX_INPUT or (size and source_fd is None):
        raise ValueError("Invalid transport input size")
    records = describe(snapshot)
    deadline = monotonic() + 30

    def check():
        if cancelled():
            raise InterruptedError("Signature transport cancelled")
        if monotonic() >= deadline:
            raise TimeoutError("Signature transport deadline")

    def copy(source, length):
        offset = 0
        while offset < length:
            check()
            chunk = os.pread(source, min(1024**2, length - offset), offset)
            if not chunk:
                raise ValueError("Truncated transport source")
            offset += len(chunk)
            view = memoryview(chunk)
            while view:
                check()
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("Incomplete transport write")
                view = view[written:]

    fd = os.memfd_create("nexus-scanner-transport", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        for (_, source), (_, length) in zip(snapshot.bindings, records):
            copy(source, length)
        if source_fd is not None:
            if os.fstat(source_fd).st_size != size:
                raise ValueError("Transport candidate size mismatch")
            copy(source_fd, size)
        seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, seals)
        if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & seals != seals:
            raise ValueError("Transport not sealed")
        os.lseek(fd, 0, os.SEEK_SET)
        check()
        yield fd
    finally:
        os.close(fd)


# Standalone code: systemd runs /usr/bin/python3 -I -S -c, even when the
# controller's source package is in a private directory. No profile imports.
# Only fixed metadata and byte lengths are interpreted before isolation.
RECEIVER = r"""
import fcntl, hashlib, json, os, re, sys

records, manifest_expected, input_size, input_hash = json.loads(sys.argv[1])
argv = sys.argv[2:]
if len(records) != 6 or not re.fullmatch(r"[0-9a-f]{64}", manifest_expected):
    raise ValueError("Invalid transport manifest")
total = 0
for i, (name, size) in enumerate(records):
    label = ("main", "daily", "bytecode")[i // 2]
    pattern = label + (r"-[1-9][0-9]{0,9}\.cvd\.sign" if i % 2 else r"\.cvd")
    cap = 1024**2 if i % 2 else 256 * 1024**2
    if not re.fullmatch(pattern, name) or type(size) is not int or not 0 < size <= cap:
        raise ValueError("Invalid transport file")
    total += size
if total > 256 * 1024**2 or type(input_size) is not int or not 0 <= input_size <= 64 * 1024**2:
    raise ValueError("Transport budget exceeded")
if not re.fullmatch(r"[0-9a-f]{64}", input_hash):
    raise ValueError("Invalid candidate digest")
seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL

def receive(size):
    fd = os.memfd_create("nexus-received", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    digest = hashlib.sha256()
    while size:
        chunk = os.read(0, min(size, 1024**2))
        if not chunk:
            raise ValueError("Truncated transport")
        size -= len(chunk)
        digest.update(chunk)
        view = memoryview(chunk)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("Incomplete receiver write")
            view = view[written:]
    fcntl.fcntl(fd, fcntl.F_ADD_SEALS, seals)
    if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & seals != seals:
        raise ValueError("Received descriptor not sealed")
    os.lseek(fd, 0, os.SEEK_SET)
    return fd, digest.hexdigest()

manifest = hashlib.sha256()
bindings = []
fds = []
for name, size in records:
    fd, digest = receive(size)
    fds.append(fd)
    manifest.update(f"{name}:{size}:{digest}\n".encode("ascii"))
    bindings.extend(("--ro-bind-data", str(fd), "/signatures/" + name))
if manifest.hexdigest() != manifest_expected:
    raise ValueError("Received signatures differ from snapshot")
candidate, digest = receive(input_size)
if digest != input_hash or os.read(0, 1):
    raise ValueError("Received candidate mismatch or trailing transport bytes")
os.dup2(candidate, 0, inheritable=True)
os.close(candidate)
for fd in fds:
    os.set_inheritable(fd, True)
split = argv.index("--")
os.execv(argv[0], argv[:split] + bindings + ["--remount-ro", "/signatures"] + argv[split:])
"""
