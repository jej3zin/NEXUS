import sqlite3
from uuid import uuid4

import pytest

from nexus.selfdev_environment import preflight_environment, validate_environment, compare_inventory
from nexus.selfdev_startup import StartupJournal
from nexus.selfdev_startup_summary import encode_reports, decode_reports

REV = 'a'*40
BASE = {'apps/backend/example.py':'b'*64}
NEW = {'apps/backend/example.py':'c'*64}
CATALOG = {'backend':{'package':'d'}}


def receipt(manifest=BASE, runtime='d'*64, catalog=CATALOG):
    return preflight_environment(runtime, manifest, catalog)


def test_persisted_before_checks_and_immutable(tmp_path):
    journal = StartupJournal(tmp_path/'journal.db')
    session = str(uuid4())
    env = receipt()
    assert journal.start(session, REV, environment=env)
    assert StartupJournal(journal.database, initialize=False).get(session)['environment'] == env
    env['runtime_sha256'] = 'e'*64
    with pytest.raises(ValueError, match='environment changed'):
        journal.start(session, REV, environment=env)
    journal.record_check(session, 'backend', 'failed')
    result = journal.finish(session, {'backend':'failed'})
    assert result['environment'] == receipt()
    assert decode_reports(encode_reports([result]))[0]['environment'] == receipt()
    assert journal.recent_results()[0] == result
    assert not journal.start(session, REV, environment=receipt())


def test_receipt_write_failure_rolls_back_session(tmp_path):
    journal = StartupJournal(tmp_path/'journal.db')
    with sqlite3.connect(journal.database) as db:
        db.execute("CREATE TRIGGER reject_environment BEFORE INSERT ON selfdev_startup_environment BEGIN SELECT RAISE(ABORT, 'denied'); END")
    with pytest.raises(sqlite3.IntegrityError):
        journal.start(str(uuid4()), REV, environment=receipt())
    assert journal.running() is None


def test_legacy_read_and_upgrade(tmp_path):
    journal = StartupJournal(tmp_path/'journal.db')
    session = str(uuid4())
    journal.start(session, REV)
    result = journal.finish(session, {})
    with sqlite3.connect(journal.database) as db:
        db.execute('DROP TABLE selfdev_startup_environment')
    assert StartupJournal(journal.database, initialize=False).recent_results() == [result]
    journal = StartupJournal(journal.database)
    assert journal.start(str(uuid4()), REV, environment=receipt())


@pytest.mark.parametrize('field', ['runtime_sha256', 'source_manifest_sha256', 'dependency_catalog_sha256', 'plan_sha256'])
def test_invalid_receipt_rejected(field):
    env = receipt()
    env[field] = 'invalid'
    with pytest.raises(ValueError):
        validate_environment(env)


def test_extra_receipt_fields_rejected():
    with pytest.raises(ValueError):
        validate_environment(dict(receipt(), secret='private'))


def test_inventory_compares_only_environment_components():
    assert compare_inventory({'environment':receipt()}, {'environment':receipt(NEW)}, BASE, NEW) is True
    assert compare_inventory({'environment':receipt()}, {}, BASE, NEW) is None
    assert compare_inventory({'environment':receipt()}, {'environment':receipt(NEW, runtime='e'*64)}, BASE, NEW) is False
    assert compare_inventory({'environment':receipt()}, {'environment':receipt(NEW, catalog={'changed':{}})}, BASE, NEW) is False
    changed = receipt(NEW)
    changed['plan_sha256'] = 'f'*64
    assert compare_inventory({'environment':receipt()}, {'environment':changed}, BASE, NEW) is False
    with pytest.raises(ValueError, match='source mismatch'):
        compare_inventory({'environment':receipt()}, {'environment':receipt()}, BASE, NEW)
