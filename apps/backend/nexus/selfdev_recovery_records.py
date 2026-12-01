"""Private durable recovery drafts; no memory writes or approval.

Only independent maintenance callers may invoke this store. Digests detect
accidental changes, not a malicious rewrite by the trusted account.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import stat
from uuid import uuid4

from nexus.selfdev_correction import _digest
from nexus.selfdev_recovery_learning import draft_recovery_learning
from nexus.selfdev_startup import _session

ACTION = 'selfdev.correction.learn.archive'
MAX_RECORDS = 128
MAX_BYTES = 16 * 1024


def _source(proposal_id, candidate_session):
    return f'selfdev:recovery:{_session(proposal_id)}:{_session(candidate_session)}'


@contextmanager
def _directory(path):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise PermissionError('Canonical private learning directory required')
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError('Private learning directory required')
        yield fd
    finally:
        os.close(fd)


def _validate(record, source):
    if not isinstance(record, dict) or set(record) != {'draft', 'record_sha256'}:
        raise ValueError('Invalid learning record')
    draft = record['draft']
    if not isinstance(draft, dict) or set(draft) != {
        'proposal', 'draft_sha256', 'comparison_sha256', 'review_required',
        'persisted', 'improvement_verified', 'promotion_authorized'
    }:
        raise ValueError('Invalid recovery draft')
    proposal = draft['proposal']
    if (not isinstance(proposal, dict) or set(proposal) != {'kind', 'content', 'source', 'confidence'}
            or proposal['kind'] != 'experience' or proposal['source'] != source
            or proposal['confidence'] != 0.5 or not isinstance(proposal['content'], str)
            or not 0 < len(proposal['content']) <= 16000
            or draft['review_required'] is not True or draft['persisted'] is not False
            or draft['improvement_verified'] is not False or draft['promotion_authorized'] is not False
            or draft['draft_sha256'] != _digest(proposal)
            or not isinstance(draft['comparison_sha256'], str)
            or not re.fullmatch(r'[0-9a-f]{64}', draft['comparison_sha256'])
            or record['record_sha256'] != _digest(draft)):
        raise ValueError('Recovery record integrity mismatch')
    return record


def _read(fd, name, source):
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(handle, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o7077 or info.st_nlink != 1
                or not 0 < info.st_size <= MAX_BYTES):
            raise PermissionError('Unsafe recovery record')
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Recovery record exceeds budget')
    return _validate(json.loads(data), source)


def _result(record, *, created):
    return {**record, 'created': created, 'archive_persisted': True,
            'application_imported': False, 'memory_written': False}


def read_recovery_record(guardian, directory, *, proposal_id, candidate_session, check=lambda: None):
    check()
    guardian.require(ACTION)
    source = _source(proposal_id, candidate_session)
    with _directory(directory) as fd:
        record = _read(fd, _digest(source) + '.json', source)
    guardian.require(ACTION)
    check()
    return _result(record, created=False)


def archive_recovery(guardian, ledger, directory, *, proposal_id, worker_uid, baseline_session,
                     candidate_session, base_manifest, candidate_manifest, check=lambda: None):
    """Recompute evidence before publishing a pending draft; never accept caller text."""
    def authorize():
        check()
        guardian.require(ACTION)
        check()

    authorize()
    proposal_id = _session(proposal_id)
    source = _source(proposal_id, candidate_session)
    proposal = ledger.get(proposal_id)
    draft = draft_recovery_learning(guardian, proposal, worker_uid=worker_uid,
        baseline_session=baseline_session, candidate_session=candidate_session,
        base_manifest=base_manifest, candidate_manifest=candidate_manifest)
    record = _validate(dict(draft=draft, record_sha256=_digest(draft)), source)
    data = json.dumps(record, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    if len(data) > MAX_BYTES:
        raise ValueError('Recovery record exceeds budget')
    name = _digest(source) + '.json'
    with guardian.lock, _directory(directory) as fd:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        authorize()
        if ledger.get(proposal_id) != proposal:
            raise ValueError('Proposal changed during archive preparation')
        try:
            prior = _read(fd, name, source)
        except FileNotFoundError:
            pass
        else:
            if prior != record:
                raise ValueError('Conflicting recovery record for session')
            authorize()
            return _result(prior, created=False)
        with os.scandir(fd) as entries:
            count = 0
            for entry in entries:
                count += 1
                if count >= MAX_RECORDS:
                    raise ValueError('Recovery record capacity reached')
                if not re.fullmatch(r'[0-9a-f]{64}\.json', entry.name):
                    raise ValueError('Unexpected recovery directory entry')
        temporary = '.pending-' + uuid4().hex
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(handle, 'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            authorize()
            if ledger.get(proposal_id) != proposal:
                raise ValueError('Proposal changed before archive publication')
            authorize()
            os.link(temporary, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=fd)
        os.fsync(fd)
    return _result(record, created=True)
