"""Bounded immutable CVD inputs for the internal scanner qualification."""
import fcntl
import hashlib
import os
import re
import stat
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from time import monotonic

NAMES = ("main", "daily", "bytecode")
MAX_TOTAL = 256 * 1024**2
MAX_SIGNATURE = 1024**2
MAX_DAILY_AGE = timedelta(days=7)
MAX_FUTURE = timedelta(minutes=5)


@dataclass(frozen=True)
class SignatureSnapshot:
    bindings: tuple
    versions: tuple
    digest: str


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def snapshot_signatures(cancelled, *, directory="/var/lib/clamav"):
    """Capture only three CVDs and their versioned detached signatures.

    Other database formats are intentionally not qualified. All copies are
    sealed before verification; no live database directory reaches the scanner.
    """
    deadline = monotonic() + 30

    def check():
        if cancelled():
            raise InterruptedError("Signature snapshot cancelled")
        if monotonic() >= deadline:
            raise TimeoutError("Signature snapshot deadline")

    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW
    with ExitStack() as stack:
        root = os.open(directory, flags | os.O_DIRECTORY)
        stack.callback(os.close, root)
        # Bound directory enumeration, even if a damaged database directory
        # contains unexpected entries.
        entries = []
        with os.scandir(root) as listing:
            for entry in listing:
                check()
                if len(entries) >= 128:
                    raise ValueError("Signature directory entry budget exceeded")
                entries.append(entry.name)
        versions, files = [], []
        for name in NAMES:
            matches = [entry for entry in entries if re.fullmatch(
                name + r"-[1-9][0-9]{0,9}\.cvd\.sign", entry)]
            if name + ".cld" in entries or len(matches) != 1:
                raise ValueError("Unsupported or ambiguous signature set")
            versions.append(matches[0].split("-")[1].split(".")[0])
            files.extend((name + ".cvd", matches[0]))
        total = 0
        manifest = hashlib.sha256()
        bindings = []
        for name in files:
            check()
            handle = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root)
            source = None
            try:
                before = os.fstat(handle)
                cap = MAX_SIGNATURE if name.endswith(".sign") else MAX_TOTAL
                if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                        or not 0 < before.st_size <= cap
                        or total + before.st_size > MAX_TOTAL):
                    raise ValueError("Invalid signature file or size")
                source = os.open(f"/proc/self/fd/{handle}", os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)
                if _identity(os.fstat(source)) != _identity(before):
                    raise ValueError("Signature source changed")
                total += before.st_size
                fd = os.memfd_create("nexus-cvd", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
                stack.callback(os.close, fd)
                digest = hashlib.sha256()
                remaining = before.st_size
                while remaining:
                    check()
                    chunk = os.read(source, min(1024**2, remaining))
                    if not chunk:
                        raise ValueError("Truncated signature file")
                    remaining -= len(chunk)
                    digest.update(chunk)
                    view = memoryview(chunk)
                    while view:
                        check()
                        written = os.write(fd, view)
                        if written <= 0:
                            raise OSError("Incomplete signature snapshot")
                        view = view[written:]
                if os.read(source, 1) or _identity(os.fstat(source)) != _identity(before):
                    raise ValueError("Signature changed during capture")
                current = os.stat(name, dir_fd=root, follow_symlinks=False)
                if _identity(current) != _identity(before):
                    raise ValueError("Signature replaced during capture")
                seals = (fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW |
                         fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
                fcntl.fcntl(fd, fcntl.F_ADD_SEALS, seals)
                if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & seals != seals:
                    raise ValueError("Signature snapshot not sealed")
                manifest.update(f"{name}:{before.st_size}:{digest.hexdigest()}\n".encode("ascii"))
                bindings.append((name, f"/proc/{os.getpid()}/fd/{fd}"))
            finally:
                if source is not None:
                    os.close(source)
                os.close(handle)
        check()
        yield SignatureSnapshot(tuple(bindings), tuple(versions), manifest.hexdigest())


def verify_metadata(code, output, snapshot, *, now=None):
    """Require successful verification of each exact CVD and current daily DB.

    The build dates of main and bytecode need not be recent. Do not infer
    freshness of daily from filesystem timestamps.
    """
    if code != 0:
        raise ValueError("Signature verifier failed")
    text = output.decode("utf-8", errors="strict")
    blocks = re.split(r"(?m)^File: ", text)
    if len(blocks) != 4:
        raise ValueError("Incomplete signature verification")
    now = now if now is not None else datetime.now(timezone.utc)
    for name, version, block in zip(NAMES, snapshot.versions, blocks[1:]):
        lines = block.splitlines()
        if not lines or lines[0] != "/signatures/" + name + ".cvd":
            raise ValueError("Unexpected verified database")
        if lines.count("Verification OK.") != 1:
            raise ValueError("Database verification not confirmed")
        if re.findall(r"(?m)^Version: ([0-9]+)$", block) != [version]:
            raise ValueError("Signature version mismatch")
        dates = re.findall(r"(?m)^Build time: ([^\r\n]+)$", block)
        if len(dates) != 1:
            raise ValueError("Missing database build time")
        build = parsedate_to_datetime(dates[0])
        if build.tzinfo is None or build > now + MAX_FUTURE:
            raise ValueError("Invalid database clock")
        if name == "daily" and now - build > MAX_DAILY_AGE:
            raise ValueError("Daily signature database expired")
    return "cvd:" + ":".join(n + v for n, v in zip(NAMES, snapshot.versions)) + ":sha256:" + snapshot.digest
