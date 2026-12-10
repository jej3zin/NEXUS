"""Transactional activation of pre-staged releases, via a trusted runtime adapter.

The adapter must keep user traffic closed until commit, quiesce all writers,
use release-specific state, and keep Guardian/audit state outside release data.
No HTTP/model entry point is provided here.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import tempfile
import stat
from typing import Protocol

from nexus.guardian import Decision
from nexus.inference_reservation import InferenceBusy, reservation_status
from nexus.local_update_guardian import require_running, scope
from nexus.local_update_policy import Candidate, Evidence, UpdateMode, integration_eligible
from nexus.local_update_release import release_path, selected, switch_release

ACTION = 'local_update.install'


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate installation transaction field')
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError('Invalid installation transaction constant')


class Runtime(Protocol):
    def prepare(self, candidate: Candidate) -> None: ...
    def stop(self, sha: str) -> None: ...
    def start(self, sha: str) -> None: ...
    def healthy(self, sha: str) -> bool: ...
    def publish(self, sha: str) -> None: ...


class Installer:
    def __init__(self, root: Path, guardian, runtime: Runtime, journal):
        root = Path(root).absolute()
        meta = root.lstat()
        if (root.resolve(strict=True) != root or not stat.S_ISDIR(meta.st_mode)
                or meta.st_uid != os.getuid() or meta.st_mode & 0o077):
            raise PermissionError('Private canonical installation root required')
        if not guardian.shared_control:
            raise PermissionError('Independent Guardian required')
        self.root = root
        self.guardian = guardian
        self.runtime = runtime
        self.journal = journal
        self.pending = self.root / 'pending-install.json'

    @contextmanager
    def _lock(self):
        fd = os.open(self.root / 'install.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
                raise PermissionError('Unsafe installation lock')
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)

    def _require_endurance_clear(self):
        # Called under install.lock, which the G6 supervisor holds shared.
        # An orphaned marker is not proof of cleanup; never remove it here.
        if reservation_status(self.root)["state"] != "no_marker_observed":
            raise InferenceBusy("G6 endurance or recovery blocks installation")

    def _sync(self):
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _mark(self, candidate, generation):
        # All cooperating callers own install.lock. Rename publishes a single
        # directory entry, so abrupt interruption cannot strand a second link
        # to a valid pending marker. Never replace an existing transaction.
        if os.path.lexists(self.pending):
            raise FileExistsError('Unresolved installation transaction')
        if type(generation) is not int or generation < 0:
            raise ValueError('Invalid installation generation')
        fd, name = tempfile.mkstemp(dir=self.root, prefix='.install-')
        temporary = Path(name)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump({'base': candidate.base_sha, 'head': candidate.head_sha, 'generation': generation}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            if os.path.lexists(self.pending):
                raise FileExistsError('Unresolved installation transaction')
            os.rename(temporary, self.pending)
            self._sync()
        finally:
            temporary.unlink(missing_ok=True)

    def _clear(self):
        self.pending.unlink()
        self._sync()

    def _check(self, generation, epoch):
        with self.guardian.lock:
            require_running(self.guardian)
            if (self.guardian.stop_generation() != generation or self.guardian.epoch != epoch
                    or self.guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED):
                raise PermissionError('Installation authorization revoked')

    def _rollback(self, candidate, generation, epoch):
        current = selected(self.root)
        if current not in (candidate.base_sha, candidate.head_sha):
            raise RuntimeError('Unexpected active release; manual recovery required')
        self.runtime.stop(candidate.head_sha)
        self.runtime.stop(candidate.base_sha)
        if current == candidate.head_sha:
            switch_release(self.root, current, candidate.base_sha)
        # Restore the pointer even after revocation, but never restart services
        # unless the original authorization remains valid.
        try:
            self._check(generation, epoch)
        except PermissionError:
            restart = False
        else:
            try:
                self.runtime.start(candidate.base_sha)
                if not self.runtime.healthy(candidate.base_sha):
                    raise RuntimeError('Previous release failed health check')
            except BaseException:
                self.runtime.stop(candidate.base_sha)
                raise
            try:
                self._check(generation, epoch)
            except PermissionError:
                self.runtime.stop(candidate.base_sha)
                raise
            restart = True
        self.journal.record(candidate, 'rolled_back', 'nexus')
        self._clear()
        # Published launchers reject pending transactions. Keep the health
        # probe isolated until the rollback pointer and journal are durable.
        if restart:
            try:
                self._check(generation, epoch)
                self.runtime.publish(candidate.base_sha)
            except BaseException:
                self.runtime.stop(candidate.base_sha)
                raise

    def install(self, candidate: Candidate, evidence: Evidence, approval: str, *,
                mode: UpdateMode = UpdateMode.SUPERVISED) -> None:
        # Evidence must come from a trusted verifier, not an API/model payload.
        with self._lock():
            if self.pending.exists() or self.pending.is_symlink():
                raise RuntimeError('Unresolved installation transaction')
            self._require_endurance_clear()
            if not approval or not integration_eligible(candidate, evidence,
                    current_base=selected(self.root), mode=mode,
                    guardian_allowed=True, approved=candidate):
                raise PermissionError('Installation prerequisites not met')
            release_path(self.root, candidate.head_sha)
            with self.guardian.lock:
                generation = self.guardian.stop_generation()
                epoch = self.guardian.epoch
                if self.guardian.policy.evaluate(ACTION) != Decision.APPROVAL_REQUIRED:
                    raise PermissionError('Explicit installation approval required')
                self.guardian.require(ACTION, scope=scope(candidate), approval=approval)
                self._check(generation, epoch)
            self._mark(candidate, generation)
            try:
                self.journal.record(candidate, 'installation_started', 'nexus')
                self.runtime.stop(candidate.base_sha)
                self._check(generation, epoch)
                self.runtime.prepare(candidate)
                self.journal.record(candidate, 'backup_created', 'nexus')
                self._check(generation, epoch)
                switch_release(self.root, candidate.base_sha, candidate.head_sha)
                self._check(generation, epoch)
                self.runtime.start(candidate.head_sha)
                if not self.runtime.healthy(candidate.head_sha):
                    raise RuntimeError('Candidate failed health check')
                self._check(generation, epoch)
                self._clear()
            except Exception:
                if self.pending.exists():
                    self._rollback(candidate, generation, epoch)
                raise
            # Publication is after durable commit. Adapter must retry publication
            # on startup if interrupted; it must not start serving before commit.
            try:
                self._check(generation, epoch)
                self.runtime.publish(candidate.head_sha)
                self._check(generation, epoch)
                self.journal.record(candidate, 'deployed', 'nexus')
            except BaseException:
                # Publication may have accepted writes. Do not discard the new
                # state by silently reverting after the commit point.
                self.runtime.stop(candidate.head_sha)
                self.journal.record(candidate, 'blocked', 'nexus')
                raise

    def recover_interrupted(self) -> bool:
        with self._lock():
            if not os.path.lexists(self.pending):
                return False
            self._require_endurance_clear()
            fd = os.open(self.pending, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd) as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                        or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 4096):
                    raise PermissionError('Unsafe installation transaction')
                raw = stream.read(4097)
            if len(raw) > 4096:
                raise ValueError('Oversized installation transaction')
            doc = json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_reject_constant)
            if (not isinstance(doc, dict) or set(doc) != {'base', 'head', 'generation'}
                    or type(doc['generation']) is not int or doc['generation'] < 0):
                raise ValueError('Invalid installation transaction')
            self._rollback(Candidate(doc['base'], doc['head']), doc['generation'], self.guardian.epoch)
            return True
