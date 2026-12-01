import os

import pytest

from nexus import selfdev_startup_provision as provision


@pytest.fixture
def state(tmp_path, monkeypatch):
    storage = tmp_path / 'state'
    storage.mkdir(mode=0o700)
    uid = os.getuid() or 1000
    # Only identity and ancestor checks simulated; real exclusive creation.
    monkeypatch.setattr(provision.os, 'getresuid', lambda: (uid,) * 3)
    real_check = provision._check_file
    monkeypatch.setattr(provision, '_check_directory', lambda *a, **k: None)
    monkeypatch.setattr(provision, '_check_file', lambda path, owner: real_check(path, os.getuid()))
    monkeypatch.setattr(provision, 'check_maintenance_boundary', lambda **k: None)
    return storage, dict(maintenance_uid=uid, application_uid=uid+1)


def test_prepare_is_idempotent(state):
    storage, ids = state
    provision.prepare_state(storage, **ids)
    assert {p.name for p in storage.iterdir()} == set(provision.DATABASES)
    for name in provision.DATABASES:
        assert (storage/name).stat().st_mode & 0o777 == 0o600
    db = storage/'guardian.db'
    db.write_bytes(b'existing database')
    before = db.stat().st_ino
    provision.prepare_state(storage, **ids)
    assert db.read_bytes() == b'existing database' and db.stat().st_ino == before


def test_reject_symlink_before_creation(state):
    storage, ids = state
    target = storage.parent/'outside'
    target.write_bytes(b'unchanged')
    (storage/'startup.db').symlink_to(target)
    with pytest.raises(PermissionError):
        provision.prepare_state(storage, **ids)
    assert target.read_bytes() == b'unchanged'
    assert not (storage/'guardian.db').exists()


def test_reject_unsafe_sidecar(state):
    storage, ids = state
    sidecar = storage/'guardian.db-wal'
    sidecar.touch(mode=0o644)
    with pytest.raises(PermissionError):
        provision.prepare_state(storage, **ids)
    assert not (storage/'review.db').exists()


def test_reject_same_identity(state):
    storage, ids = state
    ids['application_uid'] = ids['maintenance_uid']
    with pytest.raises(PermissionError):
        provision.prepare_state(storage, **ids)
    assert not list(storage.iterdir())


def test_reject_noncanonical_storage(state):
    storage, ids = state
    alias = storage.parent/'alias'
    alias.symlink_to(storage, target_is_directory=True)
    with pytest.raises(ValueError):
        provision.prepare_state(alias, **ids)
    assert not list(storage.iterdir())
