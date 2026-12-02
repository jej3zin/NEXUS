from uuid import uuid4
from hashlib import sha256

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.selfdev_process import ProcessReport
from nexus.selfdev_startup_service import StartupService, READ_ACTION
from nexus.selfdev_startup_runner import ACTION
from nexus.selfdev_startup_artifacts import WRITE_ACTION, READ_ACTION as ARTIFACT_READ
from nexus import selfdev_startup_fullstack as fullstack
from nexus.selfdev_validation_plan import CHECKS

REV = 'a' * 40


@pytest.fixture
def case(tmp_path, monkeypatch):
    storage = tmp_path / 'storage'
    storage.mkdir(mode=0o700)
    (storage / 'startup.db').touch(mode=0o600)
    rootfs = tmp_path / 'runtime'
    rootfs.mkdir()
    workspaces = {check.name: tmp_path / check.name for check in CHECKS}
    source = "apps/backend/nexus/main.py"
    content = b"trusted fixture"
    for path in workspaces.values():
        path.mkdir(mode=0o700)
        (path / source).parent.mkdir(parents=True)
        (path / source).write_bytes(content)
    guardian = RuntimeGuardian(storage / 'guardian.db', Policy(allowed=frozenset({
        ACTION, READ_ACTION, WRITE_ACTION, ARTIFACT_READ, fullstack.WORKER_ACTION,
        'guardian.stop', 'guardian.resume'})))
    service = StartupService(guardian, storage=storage, check_boundary=lambda: None)
    seen = []
    def fake(name, **kwargs):
        kwargs['guardian'].require(fullstack.WORKER_ACTION)
        assert kwargs['workspace'] == workspaces[name]
        seen.append(name)
        return ProcessReport('passed', 0, name.encode())
    monkeypatch.setattr(fullstack, 'run_check_report', fake)
    return service, guardian, dict(rootfs=rootfs, workspaces=workspaces, manifest={source: sha256(content).hexdigest()}, verify_dependencies=lambda check, authorize: authorize()), seen


def test_all_worker_results_persist(case):
    service, _, paths, seen = case
    session = str(uuid4())
    result = service.validate_fullstack(session, REV, **paths)
    assert seen == [check.name for check in CHECKS]
    assert result['state'] == 'incomplete'
    for category in ('backend', 'frontend', 'desktop'):
        assert result['checks'][category] == 'passed'
    assert result['checks']['integrity'] == 'unavailable'
    for name in seen:
        assert service.read_artifact(session, name).output == name.encode()
    assert service.validate_fullstack(session, REV, **paths) is None
    assert len(seen) == 6


def test_missing_write_authorization(case):
    service, guardian, paths, seen = case
    guardian.policy = Policy(allowed=frozenset({ACTION, fullstack.WORKER_ACTION}))
    with pytest.raises(PermissionError):
        service.validate_fullstack(str(uuid4()), REV, **paths)
    assert seen == [] and service.database.stat().st_size == 0


def test_duplicate_workspace_rejected(case):
    service, _, paths, seen = case
    paths['workspaces']['vitest'] = paths['workspaces']['typescript']
    with pytest.raises(ValueError, match='overlap'):
        service.validate_fullstack(str(uuid4()), REV, **paths)
    assert seen == []


def test_artifact_write_failure_stops_remaining(case, monkeypatch):
    service, _, paths, seen = case
    def fail(*args, **kwargs):
        raise OSError('disk unavailable')
    monkeypatch.setattr(fullstack.StartupArtifacts, 'record', fail)
    result = service.validate_fullstack(str(uuid4()), REV, **paths)
    assert result['state'] == 'incomplete'
    assert all(value == 'unavailable' for value in result['checks'].values())
    assert seen == ['python-tests']


def test_failed_worker_result_preserved(case, monkeypatch):
    service, _, paths, _ = case
    monkeypatch.setattr(fullstack, 'run_check_report', lambda *args, **kwargs: ProcessReport('failed', 1, b'failure'))
    session = str(uuid4())
    result = service.validate_fullstack(session, REV, **paths)
    assert result['state'] == 'failed'
    assert service.read_artifact(session, 'vitest').outcome == 'failed'


def test_revocation_stops_worker(case, monkeypatch):
    service, guardian, paths, seen = case
    def revoke(name, **kwargs):
        seen.append(name)
        guardian.set_stopped(True)
        guardian.set_stopped(False)
        return ProcessReport('passed', 0)
    monkeypatch.setattr(fullstack, 'run_check_report', revoke)
    result = service.validate_fullstack(str(uuid4()), REV, **paths)
    assert result['state'] == 'blocked'
    assert result['checks']['backend'] == 'unavailable'
    assert seen == ['python-tests']


def test_read_requires_separate_permission(case):
    service, guardian, paths, _ = case
    session = str(uuid4())
    service.validate_fullstack(session, REV, **paths)
    guardian.policy = Policy(allowed=frozenset({READ_ACTION}))
    assert service.recent_results()
    with pytest.raises(PermissionError):
        service.read_artifact(session, 'python-tests')


@pytest.mark.parametrize('outcome', ['failed', 'timeout'])
def test_negative_outcome_survives_artifact_failure(case, monkeypatch, outcome):
    service, _, paths, seen = case
    def run(name, **kwargs):
        seen.append(name)
        return ProcessReport(outcome, 1)
    def fail(*args, **kwargs):
        raise OSError('artifact unavailable')
    monkeypatch.setattr(fullstack, 'run_check_report', run)
    monkeypatch.setattr(fullstack.StartupArtifacts, 'record', fail)
    result = service.validate_fullstack(str(uuid4()), REV, **paths)
    assert result['state'] == 'failed'
    assert result['checks']['backend'] == 'failed'
    assert seen == ['python-tests']


@pytest.mark.parametrize('change,outcome', [('modified','failed'), ('missing','unavailable')])
def test_workspace_source_must_match_before_launch(case, change, outcome):
    service, _, paths, seen = case
    file = paths['workspaces']['typescript'] / next(iter(paths['manifest']))
    if change == 'modified':
        file.write_bytes(b'modified')
    else:
        file.unlink()
    session = str(uuid4())
    result = service.validate_fullstack(session, REV, **paths)
    assert result['checks']['frontend'] == outcome
    assert result['checks']['desktop'] == 'unavailable'
    assert service.read_artifact(session, 'typescript').outcome == outcome
    assert seen == ['python-tests']


def test_no_manifest_no_launch(case):
    service, _, paths, seen = case
    paths['manifest'] = {}
    with pytest.raises(ValueError):
        service.validate_fullstack(str(uuid4()), REV, **paths)
    assert seen == []


def test_dependency_mismatch_stops_execution(case):
    service, _, paths, seen = case
    def reject(check, authorize):
        authorize()
        raise ValueError("Unexpected dependency")
    paths["verify_dependencies"] = reject
    session = str(uuid4())
    result = service.validate_fullstack(session, REV, **paths)
    assert result['state'] == 'incomplete'
    assert seen == []
    assert b"Dependency inventory" in service.read_artifact(session, 'python-tests').output


def test_unlisted_python_hook_blocks_before_execution(case):
    service, _, paths, seen = case
    (paths['workspaces']['python-tests']/'conftest.py').write_text('raise RuntimeError("unexpected")')
    session = str(uuid4())
    result = service.validate_fullstack(session, REV, **paths)
    assert result['state'] == 'incomplete' and seen == []
    assert b'workspace scope' in service.read_artifact(session, 'python-tests').output


def test_source_changed_during_dependency_verification_blocks_launch(case):
    service, _, paths, seen = case
    def mutate(check, authorize):
        authorize()
        (paths['workspaces'][check.name]/next(iter(paths['manifest']))).write_bytes(b'changed')
    paths['verify_dependencies'] = mutate
    result = service.validate_fullstack(str(uuid4()), REV, **paths)
    assert result['state'] == 'incomplete' and seen == []
