"""Explicit administrator-approved offline preparation, never candidate execution."""
import os
from pathlib import Path
import stat

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_boundary import check_maintenance_boundary
from nexus.selfdev_disk_budget import DiskGuard
from nexus.selfdev_job_cleanup import require_quiescent
from nexus.selfdev_offline_prepare import ACTION, SNAPSHOT_ACTION, prepare_offline_job
from nexus.selfdev_runtime_identity import require_runtime_approval
from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_startup_daemon import _root_parents
from nexus.selfdev_startup_provision import prepare_state
from nexus.selfdev_startup_runner import exclusive_session
from nexus.selfdev_startup_service import StartupService
from nexus.selfdev_worker_entry import JOBS, STATE, load_job
from nexus.selfdev_worker_trigger import MAX_BYTES, _payload

APPROVAL = Path('/etc/nexus-maintenance/prepare.json')
SOURCE = Path('/opt/nexus-validation-worker/source')
BUNDLE = Path('/opt/nexus-validation-worker/bundle')


def require_preparation_approval(payload):
    """A separate root-controlled marker binds preparation to one exact job."""
    _root_parents(APPROVAL)
    fd = os.open(APPROVAL, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 or info.st_nlink != 1):
            raise PermissionError('Unsafe preparation approval')
        if stream.read(MAX_BYTES + 1) != payload:
            raise PermissionError('Preparation approval does not match reviewed job')


def prepare_job(job):
    """Run only as the dedicated worker in its quiescent, bounded service."""
    if job.worker_uid == 0 or os.getresuid() != (job.worker_uid,) * 3:
        raise PermissionError('Independent worker identity required')
    require_runtime_approval(job.runtime_sha256)
    require_quiescent()
    payload = _payload(job)
    require_preparation_approval(payload)
    _root_parents(JOBS)
    for path in (SOURCE, BUNDLE):
        _root_parents(path / 'placeholder')
    disk = DiskGuard((STATE, JOBS))
    prepare_state(STATE, maintenance_uid=job.worker_uid, application_uid=job.application_uid)

    def boundary():
        check_maintenance_boundary(maintenance_uid=job.worker_uid,
                                   agent_uid=job.application_uid, storage=STATE)

    guardian = RuntimeGuardian(STATE / 'guardian.db', Policy(allowed=frozenset({ACTION, SNAPSHOT_ACTION})))
    service = StartupService(guardian, storage=STATE, check_boundary=boundary)
    generation = service._stop_generation()
    epoch = guardian.epoch

    class PreparationGuard:
        def require(self, action):
            if action not in (ACTION, SNAPSHOT_ACTION):
                raise PermissionError('Not an offline preparation action')
            with guardian.lock:
                service._check_storage()
                require_preparation_approval(payload)
                if disk.cancelled() or guardian.epoch != epoch or service._stop_generation() != generation:
                    raise PermissionError('Offline preparation revoked')
                guardian.require(action)
                if guardian.epoch != epoch or service._stop_generation() != generation:
                    raise PermissionError('Offline preparation revoked')

    guard = PreparationGuard()
    guard.require(ACTION)
    guard.require(SNAPSHOT_ACTION)
    with exclusive_session(service.database) as acquired:
        if not acquired:
            raise PermissionError('Validation journal busy')
        require_quiescent()
        guard.require(ACTION)
        journal = StartupJournal(service.database)
        if journal.running() is not None:
            raise PermissionError('Unresolved running session')
        try:
            journal.get(job.session)
        except KeyError:
            pass
        else:
            raise PermissionError('Recorded job cannot be prepared again')
        return prepare_offline_job(job, source=SOURCE, bundle=BUNDLE, jobs=JOBS, guardian=guard)


def main():
    os.umask(0o077)
    job = load_job()
    prepare_job(job)
    print('Offline workspaces prepared: ' + job.session)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
