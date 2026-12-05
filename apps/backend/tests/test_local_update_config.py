import os

import pytest

from nexus.local_update_config import recover_config, snapshot_config


def test_round_trip(tmp_path):
    source = tmp_path / 'config'
    source.mkdir()
    (source / 'nested').mkdir()
    (source / 'settings.json').write_text('{"offline":true}')
    (source / 'nested' / 'prefs').write_bytes(b'abc\x00')
    (source / 'secret').write_text('excluded')
    snapshot = tmp_path / 'backup'
    digest = snapshot_config(source, snapshot, ('settings.json', 'nested/prefs'))
    (source / 'settings.json').write_text('modified')
    recovered = tmp_path / 'recovered'
    recover_config(snapshot, recovered, digest)
    assert (recovered / 'settings.json').read_text() == '{"offline":true}'
    assert (recovered / 'nested' / 'prefs').read_bytes() == b'abc\x00'
    assert not (recovered / 'secret').exists()
    assert os.stat(recovered / 'settings.json').st_mode & 0o777 == 0o600
    assert (source / 'settings.json').read_text() == 'modified'
    with pytest.raises(FileExistsError):
        recover_config(snapshot, recovered, digest)


@pytest.mark.parametrize('name', ['../outside', '/etc/passwd', 'nested/../secret', 'a//b', 'a\\b'])
def test_reject_paths(tmp_path, name):
    source = tmp_path / 'config'
    source.mkdir()
    with pytest.raises(ValueError):
        snapshot_config(source, tmp_path / 'backup', (name,))
    assert not (tmp_path / 'backup').exists()


@pytest.mark.parametrize('directory', [False, True])
def test_reject_links(tmp_path, directory):
    source = tmp_path / 'config'
    source.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret').write_text('secret')
    (source / 'link').symlink_to(outside if directory else outside / 'secret')
    with pytest.raises(OSError):
        snapshot_config(source, tmp_path / 'backup', ('link/secret' if directory else 'link',))
    assert not (tmp_path / 'backup').exists()


def test_tampering_and_cleanup(tmp_path):
    source = tmp_path / 'config'
    source.mkdir()
    (source / 'a').write_text('a')
    (source / 'b').write_text('b')
    snapshot = tmp_path / 'backup'
    digest = snapshot_config(source, snapshot, ('a', 'b'))
    target = tmp_path / 'recovered'
    with pytest.raises(ValueError, match='manifest digest'):
        recover_config(snapshot, target, '0' * 64)
    (snapshot / 'files' / 'b').write_text('c')
    with pytest.raises(ValueError, match='file digest'):
        recover_config(snapshot, target, digest)
    assert not target.exists()


def test_no_overwrite_and_limits(tmp_path, monkeypatch):
    import nexus.local_update_config as config
    source = tmp_path / 'config'
    source.mkdir()
    (source / 'a').write_bytes(b'abc')
    target = tmp_path / 'backup'
    target.mkdir()
    with pytest.raises(FileExistsError):
        snapshot_config(source, target, ('a',))
    target.rmdir()
    monkeypatch.setattr(config, 'MAX_FILE', 2)
    with pytest.raises(ValueError):
        snapshot_config(source, target, ('a',))
    assert not target.exists()


def test_nested_directories_private_even_under_permissive_umask(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "a/b").mkdir(parents=True)
    (source / "a/b/note").write_text("fixture")
    previous = os.umask(0o022)
    try:
        snapshot = tmp_path / "snapshot"
        digest = snapshot_config(source, snapshot, ("a/b/note",))
        recovered = tmp_path / "recovered"
        recover_config(snapshot, recovered, digest)
        for path in (snapshot / "files", snapshot / "files/a", snapshot / "files/a/b", recovered / "a", recovered / "a/b"):
            assert path.stat().st_mode & 0o077 == 0
    finally:
        os.umask(previous)
