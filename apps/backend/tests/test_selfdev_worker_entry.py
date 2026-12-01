from hashlib import sha256
import os
from uuid import uuid4

import pytest

from nexus import selfdev_worker_entry as entry
from nexus import selfdev_startup_fullstack as fullstack
from nexus.selfdev_process import ProcessReport
from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_validation_plan import CHECKS
from nexus.selfdev_dependency_manifest import PREFIXES, LOCKS


@pytest.fixture
def case(tmp_path, monkeypatch):
    uid = os.getuid() or 1000
    data = dict(enabled=True, application_uid=uid+1, maintenance_uid=uid+2,
                worker_uid=uid, session=str(uuid4()), revision='b'*40, runtime_sha256='a'*64,
                manifest={'apps/backend/main.py':sha256(b'fixture').hexdigest()})
    digest = sha256(b'fixture').hexdigest()
    data['manifest'].update({lock: digest for lock in LOCKS.values()})
    data['dependencies'] = {group: {'lock_sha256': digest, 'entries': {'package': 'f:' + digest + ':-'}}
                            for group in PREFIXES}
    state, jobs, rootfs = (tmp_path / name for name in ('state','jobs','runtime'))
    state.mkdir(mode=0o700)
    rootfs.mkdir()
    for check in CHECKS:
        path = jobs / data['session'] / check.name
        path.mkdir(mode=0o700, parents=True)
        for name in data['manifest']:
            file = path / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b'fixture')
        dependency = path / PREFIXES[check.category] / 'package'
        dependency.parent.mkdir(parents=True)
        dependency.write_bytes(b'fixture')
    jobs.chmod(0o700)
    (jobs/data['session']).chmod(0o700)
    if os.getuid() == 0:
        for path in (jobs, *jobs.rglob('*')):
            os.chown(path, uid, uid)
    monkeypatch.setattr(entry, 'STATE', state)
    monkeypatch.setattr(entry, 'JOBS', jobs)
    monkeypatch.setattr(entry, 'ROOTFS', rootfs)
    monkeypatch.setattr(entry.os, 'getresuid', lambda: (uid,)*3)
    monkeypatch.setattr(entry, 'require_worker_budget', lambda: None)
    def measure(root, *, authorize):
        authorize()
        return 'a'*64
    monkeypatch.setattr(entry, 'runtime_digest', measure)
    from nexus import selfdev_disk_budget as disk
    monkeypatch.setattr(disk, 'require_disk_space', lambda paths: None)
    from types import SimpleNamespace
    monkeypatch.setattr(entry, 'WorkerLease', lambda job: SimpleNamespace(cancelled=lambda: False))
    monkeypatch.setattr(entry, '_root_parents', lambda path: None)
    monkeypatch.setattr(entry, 'check_maintenance_boundary', lambda **kwargs: None)
    def provision(path, **kwargs):
        for name in ('guardian.db','review.db','startup.db'):
            (path/name).touch(mode=0o600, exist_ok=True)
    monkeypatch.setattr(entry, 'prepare_state', provision)
    seen = []
    def run(name, **kwargs):
        seen.append(name)
        return ProcessReport('passed',0)
    monkeypatch.setattr(fullstack, 'run_check_report', run)
    return data, seen


@pytest.mark.parametrize('change', [{'enabled':False}, {'session':'../job'}, {'revision':'short'}, {'command':'sh'}, {'worker_uid':0}])
def test_reject_job_inputs(case, change):
    with pytest.raises(ValueError):
        entry.parse_job(dict(case[0], **change))


def test_distinct_identities(case):
    data,_ = case
    with pytest.raises(ValueError):
        entry.parse_job(dict(data, worker_uid=data['maintenance_uid']))


def test_one_shot_with_real_journal(case):
    data, seen = case
    job = entry.parse_job(data)
    result = entry.run_job(job)
    assert result['state'] == 'incomplete'
    assert seen == [c.name for c in CHECKS]
    assert entry.run_job(job) is None
    assert len(seen) == 6
    assert StartupJournal(entry.STATE/'startup.db').recent_results()[0]['revision'] == job.revision


def test_budget_denial_precedes_provision(case, monkeypatch):
    def deny():
        raise PermissionError('No cgroup')
    monkeypatch.setattr(entry, 'require_worker_budget', deny)
    with pytest.raises(PermissionError):
        entry.run_job(entry.parse_job(case[0]))
    assert not list(entry.STATE.iterdir()) and not case[1]


def test_workspace_permissions(case):
    data, seen = case
    (entry.JOBS/data['session']/'vitest').chmod(0o755)
    with pytest.raises(PermissionError):
        entry.run_job(entry.parse_job(data))
    assert not seen


def test_export_uses_durable_results_without_rerunning(case, monkeypatch):
    data, seen = case
    job = entry.parse_job(data)
    entry.run_job(job)
    published = []
    def publish(records, *, worker_uid, authorize):
        authorize()
        assert worker_uid == job.worker_uid
        published.extend(records)
    monkeypatch.setattr(entry, 'publish_results', publish)
    entry.export_job_results(job)
    assert len(published) == 1 and published[0]['session'] == job.session
    assert published[0]['state'] == 'incomplete'
    assert seen == [c.name for c in CHECKS]


def test_live_lease_required_before_provision(case, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(entry, 'WorkerLease', lambda job: SimpleNamespace(cancelled=lambda: True))
    with pytest.raises(PermissionError, match='live maintenance'):
        entry.run_job(entry.parse_job(case[0]))
    assert not list(entry.STATE.iterdir()) and not case[1]


def test_export_includes_only_safe_negative_diagnostics(case, monkeypatch):
    data, seen = case
    job = entry.parse_job(data)
    def run(name, **kwargs):
        return ProcessReport('timeout', -9, b'secret log') if name == 'python-tests' else ProcessReport('passed', 0)
    monkeypatch.setattr(fullstack, 'run_check_report', run)
    result = entry.run_job(job)
    assert result['state'] == 'failed'
    published = []
    monkeypatch.setattr(entry, 'publish_results', lambda records, **kwargs: published.extend(records))
    entry.export_job_results(job)
    assert published[0]['diagnostics'] == {'python-tests':'timeout'}
    assert 'secret log' not in str(published)


def test_approved_runtime_digest_mismatch_prevents_execution(case, monkeypatch):
    data, seen = case
    data['runtime_sha256'] = 'a'*64
    def measure(root, *, authorize):
        authorize()
        return 'b'*64
    monkeypatch.setattr(entry, 'runtime_digest', measure)
    with pytest.raises(PermissionError, match='runtime digest mismatch'):
        entry.run_job(entry.parse_job(data))
    assert not seen


def test_approved_runtime_digest_verified_before_checks(case, monkeypatch):
    data, seen = case
    data['runtime_sha256'] = 'a'*64
    def measure(root, *, authorize):
        assert root == entry.ROOTFS and not seen
        authorize()
        return 'a'*64
    monkeypatch.setattr(entry, 'runtime_digest', measure)
    assert entry.run_job(entry.parse_job(data))['state'] == 'incomplete'
    assert len(seen) == len(CHECKS)


def test_invalid_runtime_digest_denied(case):
    with pytest.raises(ValueError, match='runtime digest'):
        entry.parse_job(dict(case[0], runtime_sha256='bad'))


def test_environment_persisted_and_exported_for_measured_job(case, monkeypatch):
    data, seen = case
    data['runtime_sha256'] = 'a'*64
    def measure(root, *, authorize):
        authorize()
        return 'a'*64
    monkeypatch.setattr(entry, 'runtime_digest', measure)
    job = entry.parse_job(data)
    result = entry.run_job(job)
    env = result['environment']
    assert env['runtime_sha256'] == 'a'*64
    assert StartupJournal(entry.STATE/'startup.db', initialize=False).get(job.session)['environment'] == env
    published = []
    monkeypatch.setattr(entry, 'publish_results', lambda records, **kwargs: published.extend(records))
    entry.export_job_results(job)
    assert published[0]['environment'] == env and len(seen) == 6


def test_legacy_job_parses_but_cannot_execute(case, monkeypatch):
    data, seen = case
    del data['runtime_sha256']
    job = entry.parse_job(data)
    assert job.runtime_sha256 is None
    monkeypatch.setattr(entry, 'require_worker_budget', lambda: pytest.fail('Unapproved job reached budget preflight'))
    with pytest.raises(PermissionError, match='Approved runtime digest'):
        entry.run_job(job)
    assert not list(entry.STATE.iterdir()) and not seen


def test_disk_denial_precedes_state_provision(case, monkeypatch):
    from nexus import selfdev_disk_budget as disk
    def deny(paths):
        assert paths[0] == entry.STATE and len(paths) == 7
        raise PermissionError('disk capacity')
    monkeypatch.setattr(disk, 'require_disk_space', deny)
    with pytest.raises(PermissionError, match='disk capacity'):
        entry.run_job(entry.parse_job(case[0]))
    assert not list(entry.STATE.iterdir()) and not case[1]


def test_disk_loss_during_dependency_check_stops_launch(case, monkeypatch):
    from nexus import selfdev_disk_budget as disk
    probes = []
    def probe(paths):
        probes.append(paths)
        if len(probes) >= 3:
            raise PermissionError('disk capacity')
    monkeypatch.setattr(disk, 'require_disk_space', probe)
    # Cache deadline remains fresh; the explicit dependency checks must detect loss.
    monkeypatch.setattr(disk, 'monotonic', lambda: 0.0)
    result = entry.run_job(entry.parse_job(case[0]))
    assert result['state'] == 'cancelled' and not case[1]
