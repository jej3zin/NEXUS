from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

import pytest

from nexus import selfdev_comparison as comparison
from nexus.selfdev_correction import _digest
from nexus.selfdev_startup import CHECKS


@pytest.fixture
def case():
    now = datetime(2026, 11, 30, tzinfo=timezone.utc)
    base = dict(session=str(uuid4()), revision='a'*40, state='failed',
                started=now.isoformat(), ended=(now+timedelta(seconds=1)).isoformat(),
                checks={k: 'failed' if k == 'backend' else 'passed' for k in CHECKS})
    candidate = dict(session=str(uuid4()), revision='b'*40, state='passed',
                     started=(now+timedelta(seconds=2)).isoformat(),
                     ended=(now+timedelta(seconds=3)).isoformat(),
                     checks={k: 'passed' for k in CHECKS})
    path = 'apps/backend/nexus/example.py'
    before, after = {path:'c'*64}, {path:'d'*64}
    payload = dict(base_sha=base['revision'], candidate_sha=candidate['revision'], paths=[path],
                   provenance=json.dumps(dict(kind='startup_correction', baseline_session=base['session'],
                                              baseline_summary_sha256=_digest(base), base_manifest_sha256=_digest(before),
                                              candidate_manifest_sha256=_digest(after))))
    proposal = dict(id=str(uuid4()), digest=_digest(payload), payload=payload, state='pending')
    class Guard:
        def require(self, action):
            assert action == comparison.ACTION
    return Guard(), proposal, dict(baseline=base, candidate=candidate, base_manifest=before, candidate_manifest=after)


def compare(case):
    guard, proposal, inputs = case
    return comparison.compare_correction(guard, proposal, **inputs)


def test_reported_recovery_is_not_verified_improvement(case):
    result = compare(case)
    assert result['assessment'] == 'reported_recovery'
    assert result['checks']['backend']['outcome'] == 'observed_recovery'
    assert not result['improvement_verified'] and not result['promotion_authorized']
    assert not result['environment_equivalence_verified']
    assert case[1]['state'] == 'pending'


@pytest.mark.parametrize('state,checks,expected', [
    ('failed', {'backend':'passed','frontend':'failed'}, 'regression'),
    ('failed', {'backend':'failed'}, 'failure'),
    ('incomplete', {'backend':'passed'}, 'inconclusive'),
    ('cancelled', {'backend':'passed'}, 'inconclusive'),
    ('blocked', {'backend':'passed'}, 'inconclusive'),
])
def test_negative_and_incomplete_outcomes(case, state, checks, expected):
    case[2]['candidate'].update(state=state, checks=checks)
    assert compare(case)['assessment'] == expected


@pytest.mark.parametrize('change', ['baseline_digest','candidate_revision','same_session','chronology',
                                    'manifest','proposal_digest','terminal_proposal'])
def test_mismatched_evidence_denied(case, change):
    _, proposal, inputs = case
    if change == 'baseline_digest':
        inputs['baseline']['checks']['frontend'] = 'unavailable'
    elif change == 'candidate_revision':
        inputs['candidate']['revision'] = 'e'*40
    elif change == 'same_session':
        inputs['candidate']['session'] = inputs['baseline']['session']
    elif change == 'chronology':
        inputs['candidate']['started'] = inputs['baseline']['started']
    elif change == 'manifest':
        inputs['candidate_manifest'] = dict(inputs['base_manifest'])
    elif change == 'proposal_digest':
        proposal['payload']['paths'] = []
    else:
        proposal['state'] = 'reviewed'
    with pytest.raises(ValueError):
        compare(case)


def test_revocation_before_return(case):
    calls = []
    def require(action):
        calls.append(action)
        if len(calls) == 2:
            raise PermissionError('revoked')
    case[0].require = require
    with pytest.raises(PermissionError):
        compare(case)


def with_environment(case):
    from nexus.selfdev_environment import preflight_environment
    _, proposal, inputs = case
    for row, manifest in ((inputs['baseline'], inputs['base_manifest']), (inputs['candidate'], inputs['candidate_manifest'])):
        row['environment'] = preflight_environment('f'*64, manifest, {})
    provenance = json.loads(proposal['payload']['provenance'])
    provenance['baseline_summary_sha256'] = _digest(inputs['baseline'])
    proposal['payload']['provenance'] = json.dumps(provenance)
    proposal['digest'] = _digest(proposal['payload'])


def test_matching_inventory_not_equivalence(case):
    with_environment(case)
    result = compare(case)
    assert result['environment_inventory_matches'] is True
    assert result['assessment'] == 'reported_recovery'
    assert not result['environment_equivalence_verified'] and not result['improvement_verified']


def test_different_runtime_prevents_positive_assessment(case):
    with_environment(case)
    case[2]['candidate']['environment']['runtime_sha256'] = 'e'*64
    result = compare(case)
    assert result['environment_inventory_matches'] is False
    assert result['assessment'] == 'inconclusive'


def test_environment_source_binding(case):
    with_environment(case)
    case[2]['candidate']['environment']['source_manifest_sha256'] = 'e'*64
    with pytest.raises(ValueError, match='source mismatch'):
        compare(case)
