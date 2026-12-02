import json
import os
from uuid import uuid4

import pytest

from nexus import selfdev_recovery_records as records
from nexus.guardian import Policy
from test_selfdev_recovery_learning import case


@pytest.fixture
def archive(case, tmp_path):
    directory = tmp_path/'learning'
    directory.mkdir(mode=0o700)
    case[0].policy = Policy(allowed=case[0].policy.allowed | {records.ACTION})
    return case, directory


def save(archive, **changes):
    case, directory = archive
    inputs = dict(case[3], proposal_id=case[2]['id'])
    inputs.update(changes)
    return records.archive_recovery(case[0], case[1], directory, **inputs)


def read(archive):
    case, directory = archive
    return records.read_recovery_record(case[0], directory, proposal_id=case[2]['id'],
                                        candidate_session=case[3]['candidate_session'])


def test_archive_is_durable_and_idempotent(archive):
    case, directory = archive
    first = save(archive)
    second = save(archive)
    assert first['created'] and not second['created']
    assert second == read(archive)
    assert first['record_sha256'] == second['record_sha256']
    assert first['archive_persisted'] and not first['application_imported'] and not first['memory_written']
    assert first['draft']['review_required'] and not first['draft']['promotion_authorized']
    files = list(directory.iterdir())
    assert len(files) == 1 and files[0].stat().st_mode & 0o777 == 0o600
    assert case[1].get(case[2]['id']) == case[2]
    assert 'execute /secret' not in files[0].read_text()


def test_existing_record_remains_readable_after_export_expires(archive):
    save(archive)
    archive[0][4].clear()
    assert read(archive)['archive_persisted']
    with pytest.raises(ValueError): save(archive)


def test_corrupt_record_refused_on_read_and_retry(archive):
    save(archive)
    file = next(archive[1].iterdir())
    data = json.loads(file.read_bytes())
    data['draft']['proposal']['content'] += 'tampered'
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='integrity'): read(archive)
    with pytest.raises(ValueError, match='integrity'): save(archive)


@pytest.mark.parametrize('change', ['world_writable', 'symlink', 'hardlink', 'fifo'])
def test_unsafe_record_denied(archive, tmp_path, change):
    save(archive)
    file = next(archive[1].iterdir())
    if change == 'world_writable': file.chmod(0o666)
    elif change == 'hardlink': os.link(file, tmp_path/'hardlink')
    elif change == 'symlink':
        target = tmp_path/'outside'
        file.rename(target)
        file.symlink_to(target)
    else:
        file.unlink()
        os.mkfifo(file)
    with pytest.raises((PermissionError, OSError)): read(archive)


def test_capacity_and_unexpected_directory_entries(archive, monkeypatch):
    monkeypatch.setattr(records, 'MAX_RECORDS', 1)
    extra = archive[1]/('a'*64+'.json')
    extra.write_bytes(b'x')
    with pytest.raises(ValueError, match='capacity'): save(archive)
    extra.unlink()
    (archive[1]/'.pending-abandoned').write_bytes(b'x')
    monkeypatch.setattr(records, 'MAX_RECORDS', 128)
    with pytest.raises(ValueError, match='Unexpected'): save(archive)


def test_conflicting_record_not_replaced(archive):
    save(archive)
    case, directory = archive
    candidate = case[4][1]
    candidate['ended'] = '2026-11-30T12:00:04+00:00'
    file = next(directory.iterdir())
    before = file.read_bytes()
    with pytest.raises(ValueError, match='Conflicting'): save(archive)
    assert file.read_bytes() == before


def test_guardian_denial_and_revocation(archive):
    case, directory = archive
    allowed = case[0].policy.allowed
    case[0].policy = Policy(allowed=allowed-{records.ACTION})
    with pytest.raises(PermissionError): save(archive)
    assert not case[5] and not list(directory.iterdir())
    case[0].policy = Policy(allowed=allowed)
    def check():
        if any(p.name.startswith('.pending-') for p in directory.iterdir()):
            raise PermissionError('revoked')
    with pytest.raises(PermissionError, match='revoked'): save(archive, check=check)
    assert not list(directory.iterdir())


def test_proposal_rejected_during_comparison(archive, monkeypatch):
    case, directory = archive
    from nexus import selfdev_exported_comparison as exported
    from nexus.selfdev_startup_summary import encode_reports, decode_reports
    def reader(*, worker_uid):
        p = case[2]
        case[1].record_review(p['id'], expected_digest=p['digest'], candidate_sha=p['payload']['candidate_sha'],
                              decision='rejected', reviewer='operator', notes='Rejected')
        return decode_reports(encode_reports(case[4]))
    monkeypatch.setattr(exported, 'read_results', reader)
    with pytest.raises(ValueError, match='Proposal changed'): save(archive)
    assert not list(directory.iterdir())


def test_unsafe_directory_and_bad_ids_denied(archive):
    archive[1].chmod(0o755)
    with pytest.raises(PermissionError): save(archive)
    archive[1].chmod(0o700)
    with pytest.raises(ValueError): save(archive, candidate_session='../outside')


def test_missing_record_is_not_created_by_read(archive):
    with pytest.raises(FileNotFoundError): read(archive)
    assert not list(archive[1].iterdir())
