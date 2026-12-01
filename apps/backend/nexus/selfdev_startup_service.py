"""Startup validation entry point for the trusted maintenance process only."""
from contextlib import closing
from pathlib import Path
import os
import sqlite3
import stat

from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_artifact_retention import ACTION as RETIRE_ACTION, retire_artifacts
from nexus.selfdev_startup_artifacts import StartupArtifacts, WRITE_ACTION, READ_ACTION as ARTIFACT_READ
from nexus.selfdev_startup_fullstack import fullstack_checks, prepare_workspaces, WORKER_ACTION
from nexus.selfdev_startup_integrity import source_integrity_outcome
from nexus.selfdev_startup_runner import ACTION, run_startup

READ_ACTION = "selfdev.startup.read"


class StartupService:
    def __init__(self, guardian, *, storage, check_boundary):
        self.guardian = guardian
        self.database = Path(storage) / "startup.db"
        self.check_boundary = check_boundary

    def require(self, action):
        if action not in (ACTION, READ_ACTION, WORKER_ACTION, WRITE_ACTION, ARTIFACT_READ, RETIRE_ACTION):
            raise PermissionError("Unknown startup action")
        self._check_storage()
        before = self._stop_generation()
        self.guardian.require(action)
        if self._stop_generation() != before:
            raise PermissionError("Maintenance stop state changed")

    def _stop_generation(self):
        """Observe persistent stops shared by maintenance Guardian instances."""
        path = Path(self.guardian.path)
        marker = path.with_name(path.name + ".guardian-stop")

        def check_marker():
            try:
                marker.lstat()
            except FileNotFoundError:
                return
            raise PermissionError("Maintenance stop marker exists")

        try:
            check_marker()
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.15)) as db:
                db.execute("BEGIN")
                state = db.execute("SELECT stopped FROM guardian_state WHERE id=1").fetchone()
                generation = db.execute("SELECT COALESCE(MAX(id),0) FROM guardian_audit "
                                        "WHERE action='guardian.stop' AND decision='allow'").fetchone()[0]
            check_marker()
        except (OSError, sqlite3.Error) as exc:
            raise PermissionError("Maintenance stop state unavailable") from exc
        if state != (0,):
            raise PermissionError("Maintenance Guardian stopped")
        return generation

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
        return self._validate(session, revision, lambda journal, guard: checks, cancelled=cancelled)

    def _validate(self, session, revision, factory, *, cancelled, extra_actions=(), environment=None):
        with self.guardian.lock:
            self._check_storage()
            stop_generation = self._stop_generation()
            self.require(ACTION)
            for action in extra_actions:
                self.require(action)
            epoch = self.guardian.epoch
            if self._stop_generation() != stop_generation:
                raise PermissionError("Startup authorization revoked")
        service = self

        class RunGuard:
            def require(self, action):
                with service.guardian.lock:
                    service.require(ACTION)
                    if action != ACTION:
                        service.require(action)
                    if (service.guardian.epoch != epoch
                            or service._stop_generation() != stop_generation):
                        raise PermissionError("Startup authorization revoked")

        journal, guard = StartupJournal(self.database), RunGuard()
        checks = factory(journal, guard)
        return run_startup(journal, guard, session,
                           revision, checks, cancelled=cancelled,
                           before_write=self._check_storage, environment=environment)

    def validate_sources(self, session, revision, *, root, manifest, cancelled=lambda: False):
        """Trusted source inspection only; other check categories stay unavailable."""
        snapshot = dict(manifest) if isinstance(manifest, dict) else manifest
        return self.validate(session, revision,
                             {"integrity": lambda: source_integrity_outcome(root, snapshot)},
                             cancelled=cancelled)

    def validate_fullstack(self, session, revision, *, rootfs, workspaces, manifest, verify_dependencies, cancelled=lambda: False, environment=None):
        """Opt-in trusted maintenance path; no automatic provisioning or activation."""
        self.require(ACTION)
        rootfs, workspaces = prepare_workspaces(rootfs, workspaces, self.database.parent)
        if not isinstance(manifest, dict) or not manifest:
            raise ValueError("Trusted workspace manifest required")
        if not callable(verify_dependencies):
            raise ValueError("Trusted dependency verifier required")
        snapshot = dict(manifest)
        return self._validate(session, revision,
                              lambda journal, guard: fullstack_checks(
                                  journal, guard, session, revision, rootfs=rootfs, workspaces=workspaces,
                                  check_storage=self._check_storage, cancelled=cancelled, manifest=snapshot,
                                  verify_dependencies=verify_dependencies),
                              cancelled=cancelled, extra_actions=(WORKER_ACTION, WRITE_ACTION), environment=environment)

    def read_artifact(self, session, name):
        return StartupArtifacts(StartupJournal(self.database, initialize=False), self,
                                check_storage=self._check_storage).read(session, name)

    def recent_results(self, limit=20):
        self.require(READ_ACTION)
        result = StartupJournal(self.database, initialize=False).recent_results(limit)
        self.require(READ_ACTION)
        return result


    def retire_artifacts(self, *, limit=64, expected_plan_sha256=None):
        """Explicit private operator entry; default is read-only planning."""
        generation = self._stop_generation()
        epoch = self.guardian.epoch

        def check():
            self._check_storage()
            if self.guardian.epoch != epoch or self._stop_generation() != generation:
                raise PermissionError("Artifact retirement authorization revoked")

        with self.guardian.lock:
            return retire_artifacts(StartupJournal(self.database, initialize=False), self,
                                    limit=limit, expected_plan_sha256=expected_plan_sha256, check=check)
