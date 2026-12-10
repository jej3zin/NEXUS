"""Cross-process inference reservation for the managed Foundation.

A durable G6 marker survives supervisor loss. Normal inference and new G6
runs fail closed until a trusted recovery controller verifies cleanup.
This is a cooperative lease, not a lock on third-party GPU applications.
"""
from contextlib import contextmanager, nullcontext
import fcntl
import os
from pathlib import Path
import re
import stat

from nexus.guardian_storage import _canonical

LOCK = "inference.lock"
MARKER = "inference-endurance.run"
RUN_ID = re.compile(r"[0-9a-f]{32}")


class InferenceBusy(RuntimeError):
    pass


def _identity(meta):
    return meta.st_dev, meta.st_ino


def _private_regular(meta):
    if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
            or meta.st_mode & 0o077 or meta.st_nlink != 1):
        raise PermissionError("Unsafe inference reservation file")


@contextmanager
def _lease(managed, *, exclusive, lock_name=LOCK):
    managed = Path(managed)
    expected = _canonical(managed, True)
    directory = os.open(managed, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fd = None
    active = False
    try:
        if _identity(os.fstat(directory)) != _identity(expected):
            raise PermissionError("Managed inference directory replaced")
        fd = os.open(lock_name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=directory)
        metadata = os.fstat(fd)
        _private_regular(metadata)
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise InferenceBusy("Local inference reservation busy") from error
        active = True

        def check():
            if not active or _identity(_canonical(managed, True)) != _identity(expected):
                raise PermissionError("Inference lease unavailable")
            current = os.stat(lock_name, dir_fd=directory, follow_symlinks=False)
            _private_regular(current)
            if _identity(current) != _identity(metadata):
                raise PermissionError("Inference lease replaced")

        check()
        yield directory, check
    finally:
        active = False
        if fd is not None:
            os.close(fd)
        os.close(directory)


def _read_marker(directory):
    try:
        fd = os.open(MARKER, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        _private_regular(os.fstat(stream.fileno()))
        raw = stream.read(34)
    if re.fullmatch(rb"[0-9a-f]{32}\n", raw) is None:
        raise PermissionError("Invalid G6 recovery marker")
    return raw[:-1].decode("ascii")


@contextmanager
def endurance_lifecycle(managed):
    """Prevent managed installation while the trusted G6 supervisor runs.

    Acquire before managed admission and intent publication. The installer
    holds the same lock exclusively; emergency stop remains independent.
    """
    with _lease(managed, exclusive=False, lock_name="install.lock") as (_, check):
        check()
        yield check
        check()


@contextmanager
def host_diagnostic_inference():
    """Cooperate with the managed G6 lease for host-loopback diagnostics.

    A standalone installation without the managed directory remains supported.
    Existing but invalid storage fails closed; never create a managed root.
    This does not control independent third-party Ollama clients.
    """
    managed = Path.home() / ".local/share/nexus/managed"
    try:
        managed.lstat()
    except FileNotFoundError:
        yield
        return
    with normal_inference(managed):
        yield


@contextmanager
def normal_inference(managed):
    """Hold shared admission for the complete lifetime of one inference."""
    with _lease(managed, exclusive=False) as (directory, check):
        if _read_marker(directory) is not None:
            raise InferenceBusy("G6 recovery or endurance in progress")
        check()
        yield
        check()


@contextmanager
def endurance_reservation(managed, run_id, *, before_marker=lambda: None):
    """Acquire exclusive admission and publish a durable run marker.

    The trusted before_marker callback publishes the durable run intent
    only after exclusive admission and before any marker or workload.
    The marker is intentionally NOT removed on context exit. The caller
    must invoke finish only after a trusted cleanup observation confirms
    the exact run and all its descendants have stopped. A process death
    therefore cannot silently release normal inference while G6 may live.
    """
    if type(run_id) is not str or RUN_ID.fullmatch(run_id) is None or not callable(before_marker):
        raise ValueError("Invalid G6 reservation identity or intent callback")
    with _lease(managed, exclusive=True) as (directory, identity_check):
        if _read_marker(directory) is not None:
            raise InferenceBusy("G6 recovery required")
        identity_check()
        before_marker()
        identity_check()
        fd = os.open(MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as stream:
            stream.write((run_id+"\n").encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(directory)
        finished = False

        def check():
            identity_check()
            if finished or _read_marker(directory) != run_id:
                raise PermissionError("G6 reservation revoked")

        def finish(*, cleanup_verified):
            nonlocal finished
            check()
            if cleanup_verified is not True:
                raise PermissionError("G6 cleanup must be independently verified")
            os.unlink(MARKER, dir_fd=directory)
            os.fsync(directory)
            finished = True

        check()
        yield check, finish


def recover_reservation(managed, run_id, *, verify_quiescent, check_admission=lambda: None,
                        publication=nullcontext, before_release=lambda: None):
    """Trusted recovery only; never use user input as proof of cleanup.

    The verifier must bind the exact old supervisor/workload invocation,
    cancel it if necessary, and establish cgroup quiescence. No restart,
    new grant or PASS is implied. On any uncertainty keep the marker.
    """
    if type(run_id) is not str or RUN_ID.fullmatch(run_id) is None:
        raise ValueError("Invalid G6 recovery identity")
    check_admission()
    with _lease(managed, exclusive=True) as (directory, check):
        check_admission()
        if _read_marker(directory) != run_id:
            raise PermissionError("G6 recovery identity mismatch")
        check()
        if verify_quiescent(run_id) is not True:
            raise PermissionError("G6 recovery cleanup unverified")
        check()
        if _read_marker(directory) != run_id:
            raise PermissionError("G6 recovery marker changed")
        # Native observation happens outside the short publication lease.
        # The trusted managed caller serializes this final commit with STOP.
        with publication():
            check_admission()
            check()
            if _read_marker(directory) != run_id:
                raise PermissionError("G6 recovery marker changed")
            before_release()
            check_admission()
            os.unlink(MARKER, dir_fd=directory)
            os.fsync(directory)


def reservation_status(managed):
    """Read-only observation, not an assertion about live service state.

    A marker observed while holding the shared lock proves no cooperating
    exclusive holder exists at that instant. Recovery still needs independent
    systemd/cgroup evidence. Do not create, remove or repair any files here.
    """
    managed = Path(managed)
    expected = _canonical(managed, True)
    directory = os.open(managed, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fd = None
    try:
        if _identity(os.fstat(directory)) != _identity(expected):
            raise PermissionError("Managed inference directory replaced")
        try:
            fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=directory)
        except FileNotFoundError:
            if _read_marker(directory) is not None:
                raise PermissionError("G6 marker without reservation lock")
            return {"state": "no_marker_observed", "run_id": None}
        meta = os.fstat(fd)
        _private_regular(meta)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"state": "lease_busy", "run_id": None}
        run_id = _read_marker(directory)
        current = os.stat(LOCK, dir_fd=directory, follow_symlinks=False)
        _private_regular(current)
        if (_identity(current) != _identity(meta)
                or _identity(_canonical(managed, True)) != _identity(expected)):
            raise PermissionError("Inference reservation replaced")
        return {"state": "recovery_pending" if run_id is not None else "no_marker_observed",
                "run_id": run_id}
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)
