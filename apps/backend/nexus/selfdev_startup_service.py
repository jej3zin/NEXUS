"""Startup validation entry point for the trusted maintenance process only."""
from pathlib import Path
import os
import stat

from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_startup_integrity import source_integrity_outcome
from nexus.selfdev_startup_runner import ACTION, run_startup

READ_ACTION = "selfdev.startup.read"


class StartupService:
    def __init__(self, guardian, *, storage, check_boundary):
        self.guardian = guardian
        self.database = Path(storage) / "startup.db"
        self.check_boundary = check_boundary

    def require(self, action):
        if action not in (ACTION, READ_ACTION):
            raise PermissionError("Unknown startup action")
        self._check_storage()
        self.guardian.require(action)

    def _check_storage(self):
        self.check_boundary()
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                info = Path(str(self.database) + suffix).lstat()
            except FileNotFoundError:
                if not suffix:
                    raise
                continue
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise PermissionError("Unsafe startup journal or sidecar")

    def validate(self, session, revision, checks, *, cancelled=lambda: False):
        with self.guardian.lock:
            self.require(ACTION)
            epoch = self.guardian.epoch
        service = self

        class RunGuard:
            def require(self, action):
                with service.guardian.lock:
                    service.require(action)
                    if service.guardian.epoch != epoch:
                        raise PermissionError("Startup authorization revoked")

        return run_startup(StartupJournal(self.database), RunGuard(), session,
                           revision, checks, cancelled=cancelled,
                           before_write=self._check_storage)

    def validate_sources(self, session, revision, *, root, manifest, cancelled=lambda: False):
        """Trusted source inspection only; other check categories stay unavailable."""
        snapshot = dict(manifest) if isinstance(manifest, dict) else manifest
        return self.validate(session, revision,
                             {"integrity": lambda: source_integrity_outcome(root, snapshot)},
                             cancelled=cancelled)

    def recent_results(self, limit=20):
        self.require(READ_ACTION)
        result = StartupJournal(self.database, initialize=False).recent_results(limit)
        self.require(READ_ACTION)
        return result
