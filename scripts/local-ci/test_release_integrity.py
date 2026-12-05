import os
import pytest
from release_integrity import tree_digest, verify_release


def test_deterministic_and_tampering(tmp_path):
    root = tmp_path / 'release'
    root.mkdir(mode=0o700)
    (root / 'b').write_bytes(b'b')
    (root / 'a').write_bytes(b'a')
    expected = tree_digest(root)
    verify_release(root, expected)
    (root / 'a').write_bytes(b'x')
    with pytest.raises(PermissionError):
        verify_release(root, expected)


@pytest.mark.parametrize('change', ['addition', 'removal', 'mode', 'directory'])
def test_inventory_changes(tmp_path, change):
    (tmp_path / 'a').write_bytes(b'a')
    expected = tree_digest(tmp_path)
    if change == 'addition':
        (tmp_path / 'b').write_bytes(b'b')
    elif change == 'removal':
        (tmp_path / 'a').unlink()
    elif change == 'mode':
        (tmp_path / 'a').chmod(0o700)
    else:
        (tmp_path / 'empty').mkdir()
    with pytest.raises(PermissionError):
        verify_release(tmp_path, expected)


@pytest.mark.parametrize('kind', ['symlink', 'hardlink', 'fifo'])
def test_unsafe_files(tmp_path, kind):
    target = tmp_path / 'target'
    target.write_bytes(b'a')
    other = tmp_path / 'other'
    if kind == 'symlink':
        other.symlink_to(target)
    elif kind == 'hardlink':
        os.link(target, other)
    else:
        os.mkfifo(other)
    with pytest.raises(ValueError):
        tree_digest(tmp_path)


def test_limits(tmp_path, monkeypatch):
    import release_integrity as module
    (tmp_path / 'a').write_bytes(b'abc')
    monkeypatch.setattr(module, 'MAX_BYTES', 2)
    with pytest.raises(ValueError):
        tree_digest(tmp_path)
    monkeypatch.setattr(module, 'MAX_BYTES', 10)
    monkeypatch.setattr(module, 'MAX_ENTRIES', 0)
    with pytest.raises(ValueError):
        tree_digest(tmp_path)


def test_writable_artifact_rejected(tmp_path):
    path = tmp_path / 'a'
    path.write_bytes(b'a')
    path.chmod(0o666)
    with pytest.raises(PermissionError):
        tree_digest(tmp_path)


def test_invalid_digest(tmp_path):
    with pytest.raises(ValueError):
        verify_release(tmp_path, 'bad')
