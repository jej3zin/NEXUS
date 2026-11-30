from contextlib import closing
import sqlite3

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import open_guardian

POLICY = Policy(allowed=frozenset({'guardian.stop', 'guardian.resume'}),
                approval_required=frozenset({'local_update.validate'}))


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / 'foundation'
    data.mkdir(mode=0o700)
    legacy = data / 'nexus.db'
    legacy.touch(mode=0o600)
    return tmp_path / 'security', legacy


def test_migration_preserves_stop_and_audit(paths):
    root, legacy = paths
    old = RuntimeGuardian(legacy, POLICY)
    old.set_stopped(True)
    old_generation = old.stop_generation()
    new = open_guardian(root, legacy, POLICY)
    assert new.path == root / 'guardian.db'
    assert new.status()['stopped']
    assert new.stop_generation() == old_generation
    assert new.audit() == old.audit()
    assert new.path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(PermissionError):
        new.approve('local_update.validate', 'candidate')


def test_restore_data_does_not_revert_security(paths):
    root, legacy = paths
    old = RuntimeGuardian(legacy, POLICY)
    new = open_guardian(root, legacy, POLICY)
    assert new.status()['stopped']
    new.set_stopped(False)
    token = new.approve('local_update.validate', 'candidate')
    new.set_stopped(True)
    new.set_stopped(False)
    generation = new.stop_generation()
    # Simulate restoring an older user database that never recorded the stop.
    assert old.stop_generation() == 0
    restarted = open_guardian(root, legacy, POLICY)
    assert restarted.stop_generation() == generation
    with pytest.raises(PermissionError):
        new.require('local_update.validate', scope='candidate', approval=token)
    restarted.set_stopped(True)
    legacy.unlink()
    assert open_guardian(root, legacy, POLICY).status()['stopped']


def test_new_and_existing_empty_database(paths):
    root, legacy = paths
    assert not open_guardian(root, legacy, POLICY, fresh=True).status()['stopped']
    assert open_guardian(root.parent / 'another-security', legacy, POLICY).status()['stopped']


def test_missing_security_database_fails_closed(paths):
    root, legacy = paths
    new = open_guardian(root, legacy, POLICY, fresh=True)
    new.path.unlink()
    with pytest.raises(RuntimeError, match='missing'):
        open_guardian(root, legacy, POLICY, fresh=True)


def test_corrupt_security_database_fails_closed(paths):
    root, legacy = paths
    new = open_guardian(root, legacy, POLICY, fresh=True)
    with closing(sqlite3.connect(new.path)) as db, db:
        db.execute('DELETE FROM guardian_state')
    with pytest.raises(ValueError, match='Invalid Guardian state'):
        open_guardian(root, legacy, POLICY)


def test_partial_legacy_schema_rejected(paths):
    root, legacy = paths
    with closing(sqlite3.connect(legacy)) as db, db:
        db.execute('CREATE TABLE guardian_state(id INTEGER,stopped INTEGER)')
    with pytest.raises(ValueError, match='Incomplete'):
        open_guardian(root, legacy, POLICY)
    assert not (root / 'guardian.db').exists()


def test_reject_insecure_locations(paths):
    root, legacy = paths
    with pytest.raises(ValueError, match='outside'):
        open_guardian(legacy.parent / 'security', legacy, POLICY)
    root.mkdir(mode=0o700)
    root.chmod(0o755)  # Deliberately insecure, independent of process umask.
    assert root.stat().st_mode & 0o777 == 0o755
    with pytest.raises(PermissionError):
        open_guardian(root, legacy, POLICY)
    root.chmod(0o700)
    (root / 'guardian.db').symlink_to(legacy)
    with pytest.raises(PermissionError):
        open_guardian(root, legacy, POLICY)


def test_schema_three_data_only_restore_stops_until_explicit_resume(paths):
    from nexus.schema import initialize_schema
    root, legacy = paths
    legacy.unlink()
    initialize_schema(legacy)
    guardian = open_guardian(root, legacy, POLICY)
    assert guardian.status()['stopped']
    with pytest.raises(PermissionError):
        guardian.approve('local_update.validate', 'candidate')
    guardian.set_stopped(False)
    assert guardian.approve('local_update.validate', 'candidate')


def test_legacy_marker_only_stop_survives_migration(paths):
    root, legacy = paths
    old = RuntimeGuardian(legacy, POLICY)
    with closing(sqlite3.connect(legacy)) as writer:
        writer.execute('BEGIN IMMEDIATE')
        old.set_stopped(True)
        assert writer.execute('SELECT stopped FROM guardian_state').fetchone() == (0,)
        writer.rollback()
    migrated = open_guardian(root, legacy, POLICY)
    assert migrated.status()['stopped']
    assert migrated.stop_generation() > 0
