from hashlib import sha256
import os
from uuid import uuid4

import pytest

from nexus import selfdev_offline_prepare as prepare
from nexus.selfdev_dependency_manifest import PREFIXES, LOCKS, verify_dependencies
from nexus.selfdev_validation_plan import CHECKS
from nexus.selfdev_worker_entry import parse_job


@pytest.fixture
def case(tmp_path, monkeypatch):
    source, bundle, jobs = (tmp_path / name for name in ('source', 'bundle', 'jobs'))
    for path in (source, bundle, jobs):
        path.mkdir(mode=0o700)
    uid = os.getuid() or 1000
    data = b'fixture'
    digest = sha256(data).hexdigest()
    manifest = {name: digest for name in [*LOCKS.values(), 'apps/backend/main.py']}
    for name in manifest:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    catalogs = {}
    for group, prefix in PREFIXES.items():
        root = bundle / prefix
        root.mkdir(parents=True)
        (root / 'bin').mkdir()
        file = root / 'bin/tool'
        file.write_bytes(data)
        file.chmod(0o700)
        (root / 'link').symlink_to('bin/tool')
        catalogs[group] = {'lock_sha256': digest, 'entries': {'bin': 'd', 'bin/tool': 'f:' + digest + ':x', 'link': 'l:bin/tool'}}
    if os.getuid() == 0:
        os.chown(jobs, uid, uid)
        # Simulate identity for boundary checks; filesystem copying is real.
        monkeypatch.setattr(prepare.os, 'getuid', lambda: uid)
        monkeypatch.setattr(prepare.os, 'getresuid', lambda: (uid,)*3)
    else:
        monkeypatch.setattr(prepare.os, 'getresuid', lambda: (uid,)*3)
    job = parse_job(dict(enabled=True, application_uid=uid+1, maintenance_uid=uid+2,
                         worker_uid=uid, session=str(uuid4()), revision='a'*40,
                         manifest=manifest, dependencies=catalogs))
    class Guardian:
        def require(self, action):
            assert action in (prepare.ACTION, prepare.SNAPSHOT_ACTION)
    return job, dict(source=source, bundle=bundle, jobs=jobs, guardian=Guardian()), catalogs


def test_prepare_independent_job(case):
    job, paths, catalogs = case
    result = prepare.prepare_offline_job(job, **paths)
    assert set(result) == {c.name for c in CHECKS}
    for check in CHECKS:
        workspace = result[check.name]
        assert workspace == paths['jobs']/job.session/check.name
        assert (workspace/'apps/backend/main.py').read_bytes() == b'fixture'
        root = workspace/PREFIXES[check.category]
        verify_dependencies(workspace, check.category, catalogs[check.category]['entries'], authorize=lambda: None)
        assert (root/'link').is_symlink()
        original = paths['bundle']/PREFIXES[check.category]/'bin/tool'
        assert (root/'bin/tool').stat().st_ino != original.stat().st_ino
    assert set(p.name for p in (paths['jobs']/job.session).iterdir()) == set(result)
    with pytest.raises(FileExistsError):
        prepare.prepare_offline_job(job, **paths)


def test_tampered_bundle_rejected_before_job(case):
    job, paths, _ = case
    (paths['bundle']/PREFIXES['frontend']/'bin/tool').write_bytes(b'wrong')
    with pytest.raises(ValueError):
        prepare.prepare_offline_job(job, **paths)
    assert not list(paths['jobs'].iterdir())


def test_overlap_rejected(case):
    job, paths, _ = case
    paths['bundle'] = paths['source']
    with pytest.raises(ValueError, match='separate'):
        prepare.prepare_offline_job(job, **paths)


def test_revocation_before_copy(case):
    job, paths, _ = case
    def deny(action):
        raise PermissionError('denied')
    paths['guardian'].require = deny
    with pytest.raises(PermissionError):
        prepare.prepare_offline_job(job, **paths)
    assert not list(paths['jobs'].iterdir())


def test_failed_copy_not_published(case, monkeypatch):
    job, paths, _ = case
    def fail(*args, **kwargs):
        raise OSError('disk unavailable')
    monkeypatch.setattr(prepare, '_copy_tree', fail)
    with pytest.raises(OSError):
        prepare.prepare_offline_job(job, **paths)
    assert not list((paths['jobs']/job.session).iterdir())
    with pytest.raises(FileExistsError):
        prepare.prepare_offline_job(job, **paths)


def test_copies_do_not_share_mutations(case):
    job, paths, _ = case
    result = prepare.prepare_offline_job(job, **paths)
    frontend = [c for c in CHECKS if c.category == 'frontend']
    first, second = (result[c.name]/PREFIXES['frontend']/'bin/tool' for c in frontend[:2])
    first.write_bytes(b'changed')
    assert second.read_bytes() == b'fixture'
    assert (paths['bundle']/PREFIXES['frontend']/'bin/tool').read_bytes() == b'fixture'


def test_mutation_after_initial_verification_not_published(case, monkeypatch):
    job, paths, _ = case
    real_copy = prepare._copy_tree
    def mutate(bundle, workspace, group, entries, **kwargs):
        (bundle/PREFIXES[group]/'bin/tool').write_bytes(b'changed')
        return real_copy(bundle, workspace, group, entries, **kwargs)
    monkeypatch.setattr(prepare, '_copy_tree', mutate)
    with pytest.raises(ValueError):
        prepare.prepare_offline_job(job, **paths)
    assert not list((paths['jobs']/job.session).iterdir())
