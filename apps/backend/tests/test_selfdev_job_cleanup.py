from hashlib import sha256
import os
from uuid import uuid4

import pytest

from nexus import selfdev_job_cleanup as cleanup
from nexus.guardian import RuntimeGuardian, Policy
from nexus.selfdev_dependency_manifest import LOCKS, PREFIXES
from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_startup_summary import project_reports
from nexus.selfdev_worker_entry import parse_job
from nexus.selfdev_startup_runner import exclusive_session
from nexus.selfdev_validation_plan import CHECKS


@pytest.fixture
def case(tmp_path, monkeypatch):
    uid = os.getuid() or 1000
    digest = sha256(b'fixture').hexdigest()
    job = parse_job(dict(enabled=True, application_uid=uid+1, maintenance_uid=uid+2,
                         worker_uid=uid, session=str(uuid4()), revision='a'*40,
                         manifest={name: digest for name in LOCKS.values()},
                         dependencies={group: {'lock_sha256': digest, 'entries': {'file': 'f:'+digest+':-'}} for group in PREFIXES}))
    jobs, state = tmp_path/'jobs', tmp_path/'state'
    jobs.mkdir(mode=0o700)
    state.mkdir(mode=0o700)
    (state/'startup.db').touch(mode=0o600)
    target = jobs/job.session
    target.mkdir(mode=0o700)
    for check in CHECKS:
        workspace = target/check.name
        workspace.mkdir(mode=0o700)
        (workspace/'file').write_bytes(b'fixture')
    outside = tmp_path/'outside'
    outside.write_bytes(b'preserve')
    (target/CHECKS[0].name/'link').symlink_to(outside)
    if os.getuid() == 0:
        for path in (jobs, *jobs.rglob('*')):
            os.chown(path, uid, uid, follow_symlinks=False)
    monkeypatch.setattr(cleanup, 'JOBS', jobs)
    monkeypatch.setattr(cleanup, 'STATE', state)
    monkeypatch.setattr(cleanup.os, 'getresuid', lambda: (uid,)*3)
    monkeypatch.setattr(cleanup, 'check_maintenance_boundary', lambda **kwargs: None)
    monkeypatch.setattr(cleanup, 'require_quiescent', lambda: None)
    guardian = RuntimeGuardian(state/'guardian.db', Policy(allowed=frozenset({cleanup.ACTION,cleanup.READ_ACTION})))
    journal = StartupJournal(state/'startup.db')
    journal.start(job.session, job.revision)
    row = journal.finish(job.session, {'backend':'failed'})
    monkeypatch.setattr(cleanup, 'read_results', lambda **kwargs: project_reports([row]))
    return job, guardian, journal, target, outside


def test_cleanup_preserves_journal_and_symlink_target(case):
    job, guardian, journal, target, outside = case
    result = cleanup.cleanup_completed_job(job, guardian=guardian)
    assert result['removed_entries'] == 14
    assert not target.exists() and outside.read_bytes() == b'preserve'
    assert journal.get(job.session)['state'] == 'failed'


def test_no_export_no_cleanup(case, monkeypatch):
    job, guardian, _, target, _ = case
    monkeypatch.setattr(cleanup, 'read_results', lambda **kwargs: [])
    with pytest.raises(PermissionError, match='exported'):
        cleanup.cleanup_completed_job(job, guardian=guardian)
    assert target.exists()


def test_busy_journal(case):
    job, guardian, journal, target, _ = case
    with exclusive_session(journal.database) as acquired:
        assert acquired
        with pytest.raises(PermissionError, match='busy'):
            cleanup.cleanup_completed_job(job, guardian=guardian)
    assert target.exists()


def test_other_running_session(case):
    job, guardian, journal, target, _ = case
    journal.start(str(uuid4()), job.revision)
    with pytest.raises(PermissionError, match='running'):
        cleanup.cleanup_completed_job(job, guardian=guardian)
    assert target.exists()


def test_nonquiescent_denied(case, monkeypatch):
    job, guardian, _, target, _ = case
    def deny():
        raise PermissionError('Other processes remain')
    monkeypatch.setattr(cleanup, 'require_quiescent', deny)
    with pytest.raises(PermissionError, match='processes'):
        cleanup.cleanup_completed_job(job, guardian=guardian)
    assert target.exists()


def test_cleanup_budget(case, monkeypatch):
    job, guardian, _, target, _ = case
    monkeypatch.setattr(cleanup, 'MAX_ENTRIES', 2)
    with pytest.raises(ValueError, match='budget'):
        cleanup.cleanup_completed_job(job, guardian=guardian)
    assert target.exists()


def test_mount_denial(case, monkeypatch):
    job, guardian, _, target, _ = case
    def deny(path):
        raise PermissionError('Mounted workspace')
    monkeypatch.setattr(cleanup, '_no_mounts', deny)
    with pytest.raises(PermissionError, match='Mounted'):
        cleanup.cleanup_completed_job(job, guardian=guardian)
    assert target.exists()


def test_quiescence_checks_kernel_membership(tmp_path, monkeypatch):
    path = tmp_path/cleanup.SERVICE.lstrip('/')
    path.mkdir(parents=True)
    (path/'cgroup.procs').write_text(str(os.getpid()))
    monkeypatch.setattr(cleanup, 'CGROUP_ROOT', tmp_path)
    monkeypatch.setattr(cleanup, 'require_worker_budget', lambda: None)
    monkeypatch.setattr(cleanup, '_read', lambda file: file.read_text())
    cleanup.require_quiescent()
    (path/'cgroup.procs').write_text(str(os.getpid())+'\n999')
    with pytest.raises(PermissionError):
        cleanup.require_quiescent()
    (path/'cgroup.procs').write_text(str(os.getpid()))
    (path/'nested').mkdir()
    with pytest.raises(PermissionError):
        cleanup.require_quiescent()


def test_manual_entry_cleans_only_selected_job(case, monkeypatch):
    job, _, journal, target, outside = case
    monkeypatch.setattr(cleanup, 'load_job', lambda: job)
    previous = os.umask(0o022)
    try:
        assert cleanup.main() == 0
    finally:
        os.umask(previous)
    assert not target.exists() and outside.exists()
    assert journal.get(job.session)['revision'] == job.revision


def test_missing_workspace_refuses_partial_layout(case):
    job, guardian, _, target, _ = case
    import shutil
    shutil.rmtree(target/CHECKS[0].name)
    with pytest.raises(ValueError, match='layout'):
        cleanup.cleanup_completed_job(job, guardian=guardian)
    assert target.exists()


def test_cleanup_accepts_export_with_diagnostics(case, monkeypatch):
    job, guardian, journal, target, outside = case
    summary = project_reports([journal.get(job.session)])[0]
    summary['diagnostics'] = {'python-tests':'timeout'}
    monkeypatch.setattr(cleanup, 'read_results', lambda **kwargs: [summary])
    cleanup.cleanup_completed_job(job, guardian=guardian)
    assert not target.exists() and outside.exists()
