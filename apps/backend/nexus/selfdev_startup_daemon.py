"""Independent, opt-in Linux maintenance daemon for source inspection only.

No candidate execution, dependency installation, deployment, or self-approval.
An administrator must provision the identity, private journal and manifest.
"""
import asyncio
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
import signal
import stat
from threading import Event
from uuid import uuid4

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_boundary import check_maintenance_boundary
from nexus.selfdev_startup_bridge import SOCKET_PATH, StartupInbox
from nexus.selfdev_startup_integrity import MAX_FILES, _relative
from nexus.selfdev_startup_runner import ACTION
from nexus.selfdev_startup_service import StartupService, READ_ACTION
from nexus.selfdev_startup_summary import LIMIT
from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_startup_provision import prepare_state
from nexus.selfdev_worker_results import read_results, merge_results
from nexus.selfdev_worker_trigger import ACTION as TRIGGER_ACTION, signal_approved_job
from nexus.selfdev_worker_lease import WorkerGrant
from nexus.selfdev_availability import AvailabilityGate
from nexus.selfdev_startup_admission import capture_admission, require_admission, admission_cancelled

CONFIG = Path('/etc/nexus-maintenance/startup.json')
STATE = Path('/var/lib/nexus-maintenance')
MAX_CONFIG_BYTES = 4 * 1024 * 1024
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    application_uid: int
    maintenance_uid: int
    storage: Path
    source: Path
    revision: str
    manifest: tuple[tuple[str, str], ...]
    worker_uid: int | None = None
    automatic_worker: bool = False


def _directory(value):
    if not isinstance(value, str):
        raise ValueError('Expected absolute directory')
    path = Path(value)
    if not path.is_absolute() or path == Path('/') or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError('Expected canonical directory')
    return path


def parse_settings(data):
    fields = {'enabled', 'application_uid', 'maintenance_uid', 'storage', 'source', 'revision', 'manifest'}
    if not isinstance(data, dict) or not fields <= set(data) <= fields | {'worker_uid', 'automatic_worker'} or data['enabled'] is not True:
        raise ValueError('Explicitly enabled maintenance configuration required')
    application, maintenance = data['application_uid'], data['maintenance_uid']
    if any(type(uid) is not int or not 0 < uid < 2**32-1 for uid in (application, maintenance)) or application == maintenance:
        raise ValueError('Distinct non-root identities required')
    worker = data.get('worker_uid')
    if 'worker_uid' in data and (type(worker) is not int or not 0 < worker < 2**32-1 or worker in (application, maintenance)):
        raise ValueError('Independent worker identity required')
    automatic = data.get('automatic_worker', False)
    if type(automatic) is not bool or (automatic and worker is None):
        raise ValueError('Automatic worker requires explicit independent UID')
    storage, source = _directory(data['storage']), _directory(data['source'])
    if storage == source or storage in source.parents or source in storage.parents:
        raise ValueError('Source and private journal must be separate')
    revision, manifest = data['revision'], data['manifest']
    if not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision):
        raise ValueError('Expected full revision digest')
    if not isinstance(manifest, dict) or not 1 <= len(manifest) <= MAX_FILES:
        raise ValueError('Expected bounded source manifest')
    for name, digest in manifest.items():
        _relative(name)
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError('Invalid manifest digest')
    return Settings(application, maintenance, storage, source, revision, tuple(sorted(manifest.items())), worker, automatic)


def _root_parents(path):
    for parent in reversed(path.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise PermissionError('Unsafe administrator-controlled path')


def load_settings():
    _root_parents(CONFIG)
    fd = os.open(CONFIG, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as handle:
        info = os.fstat(handle.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 or info.st_nlink != 1):
            raise PermissionError('Unsafe administrator configuration')
        raw = handle.read(MAX_CONFIG_BYTES + 1)
    if len(raw) > MAX_CONFIG_BYTES:
        raise ValueError('Oversized configuration')
    return parse_settings(json.loads(raw))


def create_inbox(settings, stop):
    def boundary():
        check_maintenance_boundary(maintenance_uid=settings.maintenance_uid,
                                   agent_uid=settings.application_uid, storage=settings.storage)
    boundary()
    allowed = {ACTION, READ_ACTION}
    if settings.automatic_worker:
        allowed.add(TRIGGER_ACTION)
    guardian = RuntimeGuardian(settings.storage / 'guardian.db', Policy(allowed=frozenset(allowed)))
    service = StartupService(guardian, storage=settings.storage, check_boundary=boundary)
    service.require(ACTION)
    StartupJournal(service.database)
    grant = WorkerGrant()
    availability = AvailabilityGate()

    def authorize():
        return capture_admission(service, guardian, availability, stop, ACTION)

    def prepare():
        ticket = authorize()
        return lambda: validate(ticket)

    def validate(ticket=None):
        if ticket is None:
            ticket = authorize()
        require_admission(ticket, service, guardian, availability, stop, ACTION)
        result = service.validate_sources(str(uuid4()), settings.revision, root=settings.source,
                                          manifest=dict(settings.manifest),
                                          cancelled=lambda: admission_cancelled(ticket, service, guardian, availability, stop))
        if result is not None:
            logger.info('Startup inspection finished: %s', result['state'])
            if settings.automatic_worker and result['state'] == 'incomplete':
                def authorize_trigger():
                    require_admission(ticket, service, guardian, availability, stop, ACTION)
                    guardian.require(TRIGGER_ACTION)
                    require_admission(ticket, service, guardian, availability, stop, ACTION)
                try:
                    signal_approved_job(settings, authorize=authorize_trigger,
                                        arm=lambda job: grant.arm(job, authorize_trigger))
                except (OSError, ValueError, KeyError, TypeError):
                    grant.revoke()
                    logger.warning('Approved worker request unavailable or blocked')

    def reports():
        inspection = service.recent_results(LIMIT)
        if settings.worker_uid is None:
            return inspection
        try:
            worker = read_results(worker_uid=settings.worker_uid)
        except FileNotFoundError:
            return inspection
        service.require(READ_ACTION)
        return merge_results(inspection, worker)

    return StartupInbox(application_uid=settings.application_uid, authorize=authorize, validate=validate,
                        reports=reports, worker_uid=settings.worker_uid if settings.automatic_worker else None,
                        lease=grant.require if settings.automatic_worker else None,
                        availability=availability.update, prepare=prepare)


async def serve(settings):
    stop = Event()
    inbox = create_inbox(settings, stop)
    _root_parents(SOCKET_PATH.parent)
    info = SOCKET_PATH.parent.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != settings.maintenance_uid
            or info.st_mode & 0o022):
        raise PermissionError('Unsafe maintenance socket directory')
    # Do not unlink an existing endpoint or replace another daemon.
    if os.path.lexists(SOCKET_PATH):
        raise FileExistsError('Maintenance socket already exists')
    loop = asyncio.get_running_loop()
    shutdown = asyncio.Event()

    def halt():
        stop.set()
        shutdown.set()

    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, halt)
    server = None
    bound = None
    try:
        server = await asyncio.start_unix_server(inbox.handle, path=SOCKET_PATH, start_serving=False)
        bound = SOCKET_PATH.lstat()
        SOCKET_PATH.chmod(0o660)
        await server.start_serving()
        await shutdown.wait()
    finally:
        stop.set()
        if server is not None:
            server.close()
            await server.wait_closed()
        if inbox.active is not None:
            await inbox.active
        if bound is not None:
            try:
                current = SOCKET_PATH.lstat()
                if (current.st_dev, current.st_ino) == (bound.st_dev, bound.st_ino):
                    SOCKET_PATH.unlink()
            except FileNotFoundError:
                pass
        for signum in (signal.SIGTERM, signal.SIGINT):
            loop.remove_signal_handler(signum)


def main():
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    if settings.storage != STATE:
        raise ValueError("Expected system maintenance state directory")
    prepare_state(settings.storage, maintenance_uid=settings.maintenance_uid,
                  application_uid=settings.application_uid)
    asyncio.run(serve(settings))


if __name__ == '__main__':
    main()
