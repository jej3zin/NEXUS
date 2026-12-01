import json
from uuid import uuid4

import pytest

from nexus import selfdev_exported_comparison as exported
from nexus.selfdev_correction import _digest
from nexus.selfdev_environment import preflight_environment
from nexus.selfdev_startup_summary import encode_reports, decode_reports


@pytest.fixture
def case(monkeypatch):
    name = 'apps/backend/nexus/example.py'
    before, after = {name:'a'*64}, {name:'b'*64}
    base = dict(session=str(uuid4()), revision='c'*40, state='failed',
                started='2026-11-30T12:00:00+00:00', ended='2026-11-30T12:00:01+00:00',
                checks={'backend':'failed','frontend':'passed','desktop':'passed'},
                environment=preflight_environment('e'*64,before,{'backend':{'package':'f'}}))
    new = dict(session=str(uuid4()), revision='d'*40, state='incomplete',
               started='2026-11-30T12:00:02+00:00', ended='2026-11-30T12:00:03+00:00',
               checks={k:'passed' for k in exported.WORKER_CATEGORIES},
               environment=preflight_environment('e'*64,after,{'backend':{'package':'f'}}))
    payload = dict(base_sha=base['revision'],candidate_sha=new['revision'],paths=[name],
                   provenance=json.dumps(dict(kind='startup_correction',baseline_session=base['session'],
                    baseline_summary_sha256=_digest(base),base_manifest_sha256=_digest(before),
                    candidate_manifest_sha256=_digest(after))))
    proposal = dict(id=str(uuid4()),state='pending',payload=payload,digest=_digest(payload))
    rows, reads = [base,new], []
    def read(*,worker_uid):
        reads.append(worker_uid)
        return decode_reports(encode_reports(rows))
    monkeypatch.setattr(exported,'read_results',read)
    class Guard:
        def require(self, action):
            assert action in (exported.ACTION,exported.COMPARE_ACTION)
    inputs = dict(worker_uid=65534,baseline_session=base['session'],candidate_session=new['session'],
                  base_manifest=before,candidate_manifest=after)
    return Guard(),proposal,inputs,rows,reads


def run(case):
    return exported.compare_exported(case[0],case[1],**case[2])


def test_worker_scope_recovery_does_not_claim_full_improvement(case):
    result = run(case)
    assert result['worker_scope_recovery_reported'] is True
    assert result['assessment']=='inconclusive'
    assert result['report_source']=='worker_export'
    assert not result['improvement_verified'] and not result['promotion_authorized']
    assert case[4]==[65534]


@pytest.mark.parametrize('change',['different_runtime','missing_receipt','missing_check','cancelled','regression'])
def test_recovery_requires_matching_receipts_and_all_worker_checks(case,change):
    row = case[3][1]
    if change=='different_runtime': row['environment']['runtime_sha256']='f'*64
    elif change=='missing_receipt': del row['environment']
    elif change=='missing_check': del row['checks']['frontend']
    elif change=='cancelled': row['state']='cancelled'
    else: row.update(state='failed',checks={'backend':'passed','frontend':'failed','desktop':'passed'})
    assert run(case)['worker_scope_recovery_reported'] is False


@pytest.mark.parametrize('change',['missing_session','same_session','changed_baseline','wrong_revision','wrong_source'])
def test_mismatch_denied(case,change):
    if change=='missing_session': case[3].pop()
    elif change=='same_session': case[2]['candidate_session']=case[2]['baseline_session']
    elif change=='changed_baseline': case[3][0]['checks']['desktop']='unavailable'
    elif change=='wrong_revision': case[3][1]['revision']='f'*40
    else: case[3][1]['environment']['source_manifest_sha256']='f'*64
    with pytest.raises(ValueError): run(case)


def test_denied_before_read(case):
    def deny(action): raise PermissionError('denied')
    case[0].require=deny
    with pytest.raises(PermissionError): run(case)
    assert not case[4]


def test_revoked_after_read(case):
    def require(action):
        if case[4]: raise PermissionError('revoked')
    case[0].require=require
    with pytest.raises(PermissionError): run(case)


def test_real_worker_owned_export_file(case):
    import os
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from nexus.selfdev_worker_results import read_results
    if os.getuid() != 0:
        pytest.skip('Root-controlled export fixture required')
    with TemporaryDirectory(prefix='nexus-comparison-', dir='/var/lib') as directory:
        root = Path(directory)
        root.chmod(0o2750)
        os.chown(root, 65534, 65534)
        root.chmod(0o2750)
        target = root/'recent.json'
        target.write_bytes(encode_reports(case[3]))
        os.chown(target, 65534, 65534)
        target.chmod(0o640)
        assert read_results(worker_uid=65534, root=root) == decode_reports(target.read_bytes())
        from functools import partial
        # Restore the real reader with the independently controlled fixture root.
        from unittest.mock import patch
        with patch.object(exported, 'read_results', partial(read_results, root=root)):
            assert run(case)['worker_scope_recovery_reported'] is True
            target.chmod(0o666)
            with pytest.raises(PermissionError):
                run(case)
