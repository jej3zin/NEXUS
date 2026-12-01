from hashlib import sha256
import json
from threading import RLock
from uuid import uuid4

import pytest

from nexus import selfdev_correction as correction


@pytest.fixture
def case(tmp_path):
    name = 'apps/backend/nexus/example.py'
    roots = [tmp_path / x for x in ('base', 'candidate')]
    manifests = []
    for root, data in zip(roots, (b'old', b'new')):
        path = root / name
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        manifests.append({name: sha256(data).hexdigest()})
    class Guard:
        lock = RLock()
        def require(self, action):
            assert action == correction.ACTION
    inputs = dict(baseline=dict(session=str(uuid4()), revision='a'*40, state='failed',
                                checks={'backend':'failed'}, started='2026-11-30T12:00:00+00:00',
                                ended='2026-11-30T12:00:01+00:00'), candidate_sha='b'*40,
                  base_root=roots[0], candidate_root=roots[1], base_manifest=manifests[0],
                  candidate_manifest=manifests[1], rationale='Investigate a reviewed candidate', risk='medium')
    return Guard(), inputs, name


def draft(case):
    guardian, inputs, name = case
    return correction.draft_correction(guardian, allowed_paths={name}, **inputs)


def test_draft_binds_source_and_baseline(case):
    _, inputs, name = case
    result = draft(case)
    assert result['paths'] == [name]
    assert result['base_sha'] == 'a'*40 and result['candidate_sha'] == 'b'*40
    proof = json.loads(result['provenance'])
    assert proof['baseline_session'] == inputs['baseline']['session']
    assert proof['manifest_completeness_verified'] is False
    assert proof['base_manifest_sha256'] != proof['candidate_manifest_sha256']


@pytest.mark.parametrize('change', ['tampered_base','tampered_candidate','same_revision','same_root',
                                    'added_path','unchanged','no_failure','bad_risk'])
def test_invalid_candidate_denied(case, change):
    _, inputs, name = case
    if change == 'tampered_base':
        (inputs['base_root']/name).write_bytes(b'wrong')
    elif change == 'tampered_candidate':
        (inputs['candidate_root']/name).write_bytes(b'wrong')
    elif change == 'same_revision':
        inputs['candidate_sha'] = inputs['baseline']['revision']
    elif change == 'same_root':
        inputs['candidate_root'] = inputs['base_root']
    elif change == 'added_path':
        inputs['candidate_manifest']['apps/backend/extra.py'] = '0'*64
    elif change == 'unchanged':
        inputs['candidate_manifest'] = dict(inputs['base_manifest'])
    elif change == 'no_failure':
        inputs['baseline'].update(state='incomplete', checks={})
    else:
        inputs['risk'] = 'unknown'
    with pytest.raises(ValueError):
        draft(case)


def test_scope_denied(case):
    guardian, inputs, _ = case
    with pytest.raises(PermissionError):
        correction.draft_correction(guardian, allowed_paths=set(), **inputs)


def test_lock_change_denied(case):
    guardian, inputs, _ = case
    path = 'apps/backend/uv.lock'
    inputs['base_manifest'][path] = 'a'*64
    inputs['candidate_manifest'][path] = 'b'*64
    with pytest.raises(PermissionError, match='Dependency'):
        correction.draft_correction(guardian, allowed_paths=set(inputs['base_manifest']), **inputs)


def test_submission_remains_pending(case):
    guardian, inputs, name = case
    class Ledger:
        allowed_paths = {name}
        def submit(self, **payload):
            return dict(state='pending', payload=payload)
    result = correction.submit_correction(guardian, Ledger(), **inputs)
    assert result['state'] == 'pending'
    assert result['payload']['paths'] == [name]


def test_revocation_prevents_submission(case):
    guardian, inputs, name = case
    count = 0
    def require(action):
        nonlocal count
        count += 1
        if count >= 5:
            raise PermissionError('revoked')
    guardian.require = require
    class Ledger:
        allowed_paths = {name}
        def submit(self, **payload):
            pytest.fail('Revoked proposal submitted')
    with pytest.raises(PermissionError):
        correction.submit_correction(guardian, Ledger(), **inputs)
