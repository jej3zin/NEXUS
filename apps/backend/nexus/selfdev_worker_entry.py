"""Opt-in one-shot worker; never called from an agent or the inspection daemon.

Administrator supplies a reviewed runtime, one-use workspaces and manifest.
The worker keeps its own Guardian and journal, separate from maintenance.
"""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
from uuid import UUID

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_boundary import check_maintenance_boundary
from nexus.selfdev_dependency_manifest import parse_catalog, verify_dependencies
from nexus.selfdev_startup_artifacts import WRITE_ACTION, READ_ACTION as ARTIFACT_READ
from nexus.selfdev_diagnostics import collect_diagnostics
from nexus.selfdev_startup_daemon import _root_parents
from nexus.selfdev_startup_integrity import MAX_FILES, _relative
from nexus.selfdev_startup_provision import prepare_state
from nexus.selfdev_startup_runner import ACTION
from nexus.selfdev_startup_service import StartupService, READ_ACTION
from nexus.selfdev_startup_summary import LIMIT
from nexus.selfdev_worker_results import ACTION as EXPORT_ACTION, publish_results
from nexus.selfdev_validation_plan import CHECKS
from nexus.selfdev_validation_worker import ACTION as WORKER_ACTION
from nexus.selfdev_worker_budget import require_worker_budget
from nexus.selfdev_disk_budget import DiskGuard
from nexus.selfdev_worker_trigger import require_request
from nexus.selfdev_worker_lease import WorkerLease
from nexus.selfdev_runtime_identity import runtime_digest, require_runtime_approval
from nexus.selfdev_environment import preflight_environment

CONFIG = Path('/etc/nexus-maintenance/worker.json')
STATE = Path('/var/lib/nexus-validation-worker')
JOBS = Path('/var/lib/nexus-validation-jobs')
ROOTFS = Path('/opt/nexus-validation-worker/rootfs')
MAX_CONFIG_BYTES = 32 * 1024 * 1024


@dataclass(frozen=True)
class Job:
    application_uid: int
    maintenance_uid: int
    worker_uid: int
    session: str
    revision: str
    manifest: tuple[tuple[str, str], ...]
    dependencies: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    runtime_sha256: str | None = None


def parse_job(value):
    fields = {'enabled', 'application_uid', 'maintenance_uid', 'worker_uid', 'session', 'revision', 'manifest', 'dependencies'}
    if not isinstance(value, dict) or not fields <= set(value) <= fields | {'runtime_sha256'} or value['enabled'] is not True:
        raise ValueError('Explicit one-shot job required')
    uids = tuple(value[k] for k in ('application_uid', 'maintenance_uid', 'worker_uid'))
    if any(type(uid) is not int or not 0 < uid < 2**32-1 for uid in uids) or len(set(uids)) != 3:
        raise ValueError('Three distinct non-root identities required')
    session, revision, manifest = value['session'], value['revision'], value['manifest']
    if not isinstance(session, str) or str(UUID(session)) != session:
        raise ValueError('Invalid job session')
    if not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision):
        raise ValueError('Invalid revision')
    if not isinstance(manifest, dict) or not 1 <= len(manifest) <= MAX_FILES:
        raise ValueError('Bounded source manifest required')
    for name, digest in manifest.items():
        _relative(name)
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError('Invalid source digest')
    runtime = value.get('runtime_sha256')
    if 'runtime_sha256' in value and (not isinstance(runtime, str) or not re.fullmatch(r'[0-9a-f]{64}', runtime)):
        raise ValueError('Invalid approved runtime digest')
    catalogs = parse_catalog(value['dependencies'], manifest)
    return Job(*uids, session, revision, tuple(sorted(manifest.items())),
               tuple((group, tuple(sorted(entries.items()))) for group, entries in sorted(catalogs.items())), runtime)


def load_job():
    _root_parents(CONFIG)
    fd = os.open(CONFIG, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as handle:
        info = os.fstat(handle.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 or info.st_nlink != 1):
            raise PermissionError('Unsafe worker configuration')
        data = handle.read(MAX_CONFIG_BYTES+1)
    if len(data) > MAX_CONFIG_BYTES:
        raise ValueError('Oversized worker configuration')
    return parse_job(json.loads(data))


def run_job(job):
    if os.getresuid() != (job.worker_uid,) * 3:
        raise PermissionError('Wrong worker identity')
    require_runtime_approval(job.runtime_sha256)
    require_worker_budget()
    lease = WorkerLease(job)
    if lease.cancelled():
        raise PermissionError("No live maintenance authorization")
    _root_parents(ROOTFS / 'placeholder')
    # Only the administrator's fixed UUID determines these workspace paths.
    workspaces = {check.name: JOBS / job.session / check.name for check in CHECKS}
    for path in (JOBS, JOBS / job.session, *workspaces.values()):
        info = path.lstat()
        if (not stat.S_ISDIR(info.st_mode) or path.resolve(strict=True) != path
                or info.st_uid != job.worker_uid or info.st_mode & 0o077):
            raise PermissionError('Private independent job directory required')
    disk = DiskGuard((STATE, *workspaces.values()))
    prepare_state(STATE, maintenance_uid=job.worker_uid, application_uid=job.application_uid)

    def boundary():
        check_maintenance_boundary(maintenance_uid=job.worker_uid,
                                   agent_uid=job.application_uid, storage=STATE)

    guardian = RuntimeGuardian(STATE / 'guardian.db', Policy(allowed=frozenset({ACTION, WORKER_ACTION, WRITE_ACTION})))
    service = StartupService(guardian, storage=STATE, check_boundary=boundary)
    environment = None
    def cancelled():
        return disk.cancelled() or lease.cancelled()

    catalogs = {group: dict(entries) for group, entries in job.dependencies}
    if job.runtime_sha256 is not None:
        generation = service._stop_generation()
        epoch = guardian.epoch

        def authorize_runtime():
            service.require(ACTION)
            if disk.cancelled() or lease.cancelled() or service._stop_generation() != generation or guardian.epoch != epoch:
                raise PermissionError('Runtime verification revoked')

        if runtime_digest(ROOTFS, authorize=authorize_runtime) != job.runtime_sha256:
            raise PermissionError('Approved runtime digest mismatch')
        environment = preflight_environment(job.runtime_sha256, dict(job.manifest), catalogs)

        def cancelled():
            try:
                return (disk.cancelled() or lease.cancelled() or guardian.epoch != epoch
                        or service._stop_generation() != generation)
            except PermissionError:
                return True

    def dependencies(check, authorize):
        disk.require()
        verify_dependencies(workspaces[check.name], check.category, catalogs[check.category],
                            authorize=authorize)
        disk.require()

    return service.validate_fullstack(job.session, job.revision, rootfs=ROOTFS,
                                      workspaces=workspaces, manifest=dict(job.manifest),
                                      verify_dependencies=dependencies, cancelled=cancelled, environment=environment)


def export_job_results(job):
    """Export durable results, including a retry after a completed session."""
    if os.getresuid() != (job.worker_uid,) * 3:
        raise PermissionError('Wrong worker identity')
    require_worker_budget()

    def boundary():
        check_maintenance_boundary(maintenance_uid=job.worker_uid,
                                   agent_uid=job.application_uid, storage=STATE)

    boundary()
    guardian = RuntimeGuardian(STATE / 'guardian.db', Policy(allowed=frozenset({READ_ACTION, EXPORT_ACTION, ARTIFACT_READ})))
    service = StartupService(guardian, storage=STATE, check_boundary=boundary)

    def authorize():
        service.require(READ_ACTION)
        guardian.require(EXPORT_ACTION)
        service.require(READ_ACTION)

    authorize()
    records = service.recent_results(LIMIT)
    if not any(row['session'] == job.session and row['revision'] == job.revision for row in records):
        raise ValueError('No durable terminal result for approved job')
    for row in records:
        diagnostics = collect_diagnostics(row, service.read_artifact)
        if diagnostics:
            row["diagnostics"] = diagnostics
    publish_results(records, worker_uid=job.worker_uid, authorize=authorize)


def main():
    os.umask(0o077)
    job = load_job()
    require_request(job)
    result = run_job(job)
    export_job_results(job)
    # No raw logs, paths, or approval tokens in systemd journal.
    print('Validation job: ' + (result['state'] if result else 'not started'))
    return 0 if result is not None and result['state'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
