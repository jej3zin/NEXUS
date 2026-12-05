from contextlib import closing
import sqlite3

import pytest

from nexus.local_update_recovery import create_bundle, recover_bundle
from nexus.schema import initialize_schema


@pytest.fixture
def installation(tmp_path):
    config = tmp_path / 'config'
    config.mkdir()
    (config / 'settings').write_text('offline')
    database = tmp_path / 'live.db'
    initialize_schema(database)
    with closing(sqlite3.connect(database)) as db:
        db.execute('CREATE TABLE memory (value TEXT)')
        db.execute("INSERT INTO memory VALUES ('original')")
        db.commit()
    return database, config


def test_combined_recovery(tmp_path, installation):
    db_path, config = installation
    bundle = tmp_path / 'bundle'
    digest = create_bundle(db_path, config, ('settings',), bundle)
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("UPDATE memory SET value='changed'")
        db.commit()
    (config / 'settings').write_text('changed')
    recovered = tmp_path / 'recovery'
    recover_bundle(bundle, recovered, digest)
    with closing(sqlite3.connect(recovered / 'database.sqlite')) as db:
        assert db.execute('SELECT value FROM memory').fetchone() == ('original',)
    assert (recovered / 'config' / 'settings').read_text() == 'offline'
    assert (config / 'settings').read_text() == 'changed'
    with pytest.raises(FileExistsError):
        recover_bundle(bundle, recovered, digest)


@pytest.mark.parametrize('file', ['database.sqlite', 'config/files/settings', 'bundle.json'])
def test_tampered_bundle_is_not_recovered(tmp_path, installation, file):
    db_path, config = installation
    bundle = tmp_path / 'bundle'
    digest = create_bundle(db_path, config, ('settings',), bundle)
    (bundle / file).write_bytes(b'corrupted')
    with pytest.raises(ValueError):
        recover_bundle(bundle, tmp_path / 'recovery', digest)
    assert not (tmp_path / 'recovery').exists()


def test_failed_bundle_is_removed(tmp_path, installation):
    db_path, config = installation
    with pytest.raises(FileNotFoundError):
        create_bundle(db_path, config, ('missing',), tmp_path / 'bundle')
    assert not (tmp_path / 'bundle').exists()
