"""One approved job signal, not a general command or privilege grant."""
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import tempfile

from nexus.selfdev_worker_results import _directory
from nexus.selfdev_startup_integrity import inspect_manifest
from nexus.selfdev_runtime_identity import require_runtime_approval

ROOT = Path('/var/lib/nexus-validation-requests')
NAME = 'approved.json'
ACTION = 'selfdev.startup.request_worker'
MAX_BYTES = 512


def _payload(job):
    digest = sha256(json.dumps(asdict(job), sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
    return json.dumps({'session': job.session, 'revision': job.revision, 'job_sha256': digest},
                      sort_keys=True, separators=(',', ':')).encode('ascii')


def _read(root, maintenance_uid, group):
    fd = os.open(root / NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != maintenance_uid
                or info.st_gid != group or info.st_nlink != 1 or info.st_mode & 0o7137):
            raise PermissionError('Unsafe validation request')
        data = stream.read(MAX_BYTES + 1)
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError('Invalid validation request size')
    return data


def publish_request(job, *, authorize, root=ROOT, arm=None):
    authorize()
    if os.getresuid() != (job.maintenance_uid,) * 3:
        raise PermissionError('Only independent maintenance may signal a job')
    require_runtime_approval(job.runtime_sha256)
    root, group = _directory(root, job.maintenance_uid)
    payload = _payload(job)
    try:
        prior = _read(root, job.maintenance_uid, group)
    except FileNotFoundError:
        prior = None
    if prior == payload:
        return False
    if prior is not None and json.loads(prior)['session'] == job.session:
        raise ValueError('Existing session cannot change its authorization')
    fd, name = tempfile.mkstemp(prefix='.request-', dir=root)
    try:
        with os.fdopen(fd, 'wb') as stream:
            if os.fstat(stream.fileno()).st_gid != group:
                raise PermissionError('Unexpected request group')
            stream.write(payload)
            stream.flush()
            os.fchmod(stream.fileno(), 0o640)
            os.fsync(stream.fileno())
        authorize()
        if arm is not None:
            arm(job)
        os.replace(name, root / NAME)
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)
    return True


def require_request(job, *, root=ROOT):
    if os.getresuid() != (job.worker_uid,) * 3:
        raise PermissionError('Wrong worker identity')
    root, group = _directory(root, job.maintenance_uid)
    if _read(root, job.maintenance_uid, group) != _payload(job):
        raise PermissionError('Request does not match the approved job')


def signal_approved_job(settings, *, authorize, arm=None):
    """The app never supplies any job parameters. Recheck listed sources."""
    from nexus.selfdev_worker_entry import load_job
    authorize()
    job = load_job()
    require_runtime_approval(job.runtime_sha256)
    if (job.application_uid, job.maintenance_uid, job.worker_uid, job.revision, job.manifest) != (
            settings.application_uid, settings.maintenance_uid, settings.worker_uid,
            settings.revision, settings.manifest):
        raise PermissionError('Worker approval does not match inspection policy')
    report = inspect_manifest(settings.source, dict(settings.manifest))
    if not report['all_listed_files_match']:
        raise PermissionError('Approved sources unavailable or changed')
    return publish_request(job, authorize=authorize, arm=arm)
