from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import os
import stat

import pytest

from nexus import selfdev_prepare_entry as entry
from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_startup_runner import exclusive_session


@dataclass(frozen=True)
class Job:
    application_uid: int = 61001
    worker_uid: int = 61002
    runtime_sha256: str = 'a' * 64
    session: str = ''
    revision: str = 'b' * 40


@pytest.fixture
def case(tmp_path, monkeypatch):
    job = Job(session=str(uuid4()))
    state, jobs = tmp_path/'state', tmp_path/'jobs'
    state.mkdir(mode=0o700)
    jobs.mkdir(mode=0o700)
    marker = tmp_path/'prepare.json'
    marker.write_bytes(entry._payload(job))
    marker.chmod(0o600)
    monkeypatch.setattr(entry, 'APPROVAL', marker)
    monkeypatch.setattr(entry, 'STATE', state)
    monkeypatch.setattr(entry, 'JOBS', jobs)
    monkeypatch.setattr(entry, 'SOURCE', tmp_path/'source')
    monkeypatch.setattr(entry, 'BUNDLE', tmp_path/'bundle')
    monkeypatch.setattr(entry, '_root_parents', lambda path: None)
    # Isolate simulated identity and administrator file ownership from the real
    # standard-library modules used by SQLite, pytest and the session lock.
    def metadata(fd):
        info = os.fstat(fd)
        return SimpleNamespace(st_mode=info.st_mode, st_uid=0, st_nlink=info.st_nlink)
    monkeypatch.setattr(entry, 'os', SimpleNamespace(getresuid=lambda: (job.worker_uid,)*3,
                        open=os.open, fdopen=os.fdopen, fstat=metadata,
                        O_RDONLY=os.O_RDONLY, O_NOFOLLOW=os.O_NOFOLLOW, O_NONBLOCK=os.O_NONBLOCK))
    seen = []
    monkeypatch.setattr(entry, 'require_quiescent', lambda: seen.append('quiescent'))
    monkeypatch.setattr(entry, 'DiskGuard', lambda paths: SimpleNamespace(cancelled=lambda: False))
    def provision(path, **kwargs):
        seen.append('provision')
        (path/'startup.db').touch(mode=0o600, exist_ok=True)
    monkeypatch.setattr(entry, 'prepare_state', provision)
    guardian = SimpleNamespace(lock=nullcontext(), epoch=0, require=lambda action: seen.append(action))
    monkeypatch.setattr(entry, 'Policy', lambda **kwargs: kwargs)
    monkeypatch.setattr(entry, 'RuntimeGuardian', lambda *a: guardian)
    service = SimpleNamespace(database=state/'startup.db', _stop_generation=lambda: 0, _check_storage=lambda: None)
    monkeypatch.setattr(entry, 'StartupService', lambda *a, **kw: service)
    def prepare(job, **kwargs):
        kwargs['guardian'].require(entry.ACTION)
        kwargs['guardian'].require(entry.SNAPSHOT_ACTION)
        seen.append('prepare')
        return {'prepared': jobs/job.session}
    monkeypatch.setattr(entry, 'prepare_offline_job', prepare)
    return SimpleNamespace(job=job, state=state, jobs=jobs, marker=marker, seen=seen, guardian=guardian)


def test_prepares_only_after_exact_approval_and_lock(case):
    assert entry.prepare_job(case.job) == {'prepared': case.jobs/case.job.session}
    assert case.seen[0] == 'quiescent' and case.seen[-1] == 'prepare'
    assert case.seen.count('quiescent') == 2
    assert StartupJournal(case.state/'startup.db').running() is None


@pytest.mark.parametrize('change', ['missing', 'different', 'writable', 'symlink', 'hardlink', 'oversized'])
def test_unsafe_approval_never_provisions(case, change):
    if change == 'missing':
        case.marker.unlink()
    elif change == 'different':
        case.marker.write_bytes(b'other job')
    elif change == 'writable':
        case.marker.chmod(0o666)
    elif change == 'symlink':
        target = case.marker.with_suffix('.target')
        case.marker.rename(target)
        case.marker.symlink_to(target)
    elif change == 'hardlink':
        os.link(case.marker, case.marker.with_suffix('.other'))
    else:
        case.marker.write_bytes(b'x' * (entry.MAX_BYTES + 1))
    with pytest.raises(OSError):
        entry.prepare_job(case.job)
    assert 'provision' not in case.seen and 'prepare' not in case.seen


def test_recorded_job_cannot_be_prepared_again(case):
    journal = StartupJournal(case.state/'startup.db')
    journal.start(case.job.session, case.job.revision)
    journal.finish(case.job.session, {}, interruption='cancelled')
    with pytest.raises(PermissionError, match='Recorded job'):
        entry.prepare_job(case.job)
    assert 'prepare' not in case.seen


def test_busy_journal_denies_preparation(case):
    with exclusive_session(case.state/'startup.db') as acquired:
        assert acquired
        with pytest.raises(PermissionError, match='journal busy'):
            entry.prepare_job(case.job)
    assert 'prepare' not in case.seen


def test_approval_revoked_during_preparation(case, monkeypatch):
    def revoked(job, **kwargs):
        case.marker.unlink()
        kwargs['guardian'].require(entry.SNAPSHOT_ACTION)
        pytest.fail('Copy permitted after revocation')
    monkeypatch.setattr(entry, 'prepare_offline_job', revoked)
    with pytest.raises(FileNotFoundError):
        entry.prepare_job(case.job)
    assert StartupJournal(case.state/'startup.db').running() is None


def test_epoch_change_denies_next_copy(case, monkeypatch):
    def revoked(job, **kwargs):
        case.guardian.epoch += 1
        kwargs['guardian'].require(entry.SNAPSHOT_ACTION)
        pytest.fail('Copy permitted after epoch change')
    monkeypatch.setattr(entry, 'prepare_offline_job', revoked)
    with pytest.raises(PermissionError, match='revoked'):
        entry.prepare_job(case.job)
