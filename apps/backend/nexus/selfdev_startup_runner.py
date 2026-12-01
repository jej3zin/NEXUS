"""Trusted Linux startup coordinator. Does not sandbox or execute candidates.

All journal writers must use the same stable lock in a private, separately
provisioned directory. Check callbacks are trusted controller functions, not
agent input. They must enforce their own execution isolation and deadlines.
"""
from contextlib import contextmanager
import fcntl
import os
import stat

from nexus.selfdev_startup import CHECKS

ACTION = "selfdev.startup.validate"


@contextmanager
def exclusive_session(database):
    directory = database.parent
    meta = directory.stat(follow_symlinks=False)
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError("Private maintenance directory required")
    path = directory / "startup.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        meta = os.fstat(fd)
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                or meta.st_mode & 0o077 or meta.st_nlink != 1):
            raise PermissionError("Unsafe startup lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def run_startup(journal, guardian, session, revision, checks, *, cancelled=lambda: False, before_write=lambda: None, environment=None):
    """Run trusted checks synchronously; call from a supervised background worker.

    Return None when another worker owns the lock or this session already exists.
    An interrupted worker is recovered only under the shared exclusive lock.
    An unavailable check or exception never produces a passing report.
    """
    if not isinstance(checks, dict) or any(k not in CHECKS or not callable(v) for k, v in checks.items()):
        raise ValueError("Invalid trusted checks")
    with exclusive_session(journal.database) as acquired:
        if not acquired:
            return None
        before_write()
        abandoned = journal.running()
        if abandoned:
            journal.finish(abandoned["session"], abandoned["checks"], interruption="cancelled")
        before_write()
        if not journal.start(session, revision, environment=environment):
            return None
        results = {}
        interruption = None
        for check in CHECKS:
            if cancelled():
                interruption = "cancelled"
                break
            try:
                guardian.require(ACTION)
            except PermissionError:
                interruption = "blocked"
                break
            try:
                outcome = checks[check]() if check in checks else "unavailable"
                if outcome not in ("passed", "failed", "unavailable"):
                    outcome = "unavailable"
            except Exception:
                outcome = "unavailable"
            before_write()
            journal.record_check(session, check, outcome)
            results[check] = outcome
            if cancelled():
                interruption = "cancelled"
                break
            try:
                guardian.require(ACTION)
            except PermissionError:
                interruption = "blocked"
                break
        before_write()
        return journal.finish(session, results, interruption=interruption)
