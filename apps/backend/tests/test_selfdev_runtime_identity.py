import os

import pytest

from nexus import selfdev_runtime_identity as runtime


@pytest.fixture
def tree(tmp_path):
    if os.getuid() != 0:
        pytest.skip('Root-owned runtime fixture required')
    root = tmp_path/'runtime'
    root.mkdir(mode=0o755)
    (root/'bin').mkdir(mode=0o755)
    file = root/'bin'/'program'
    file.write_bytes(b'program')
    file.chmod(0o755)
    (root/'link').symlink_to('/does-not-exist')
    return root, file


def measure(tree):
    return runtime.runtime_digest(tree[0], authorize=lambda: None)


def test_digest_stable_and_location_independent(tree, tmp_path):
    import shutil
    old = measure(tree)
    clone = tmp_path/'clone'
    shutil.copytree(tree[0], clone, symlinks=True)
    assert runtime.runtime_digest(clone, authorize=lambda: None) == old
    assert measure(tree) == old


@pytest.mark.parametrize('change', ['bytes','mode','link','extra'])
def test_runtime_changes_digest(tree, change):
    root, file = tree
    old = measure(tree)
    if change == 'bytes':
        file.write_bytes(b'changed')
    elif change == 'mode':
        file.chmod(0o644)
    elif change == 'link':
        (root/'link').unlink()
        (root/'link').symlink_to('/different')
    else:
        (root/'extra').write_bytes(b'extra')
    assert measure(tree) != old


@pytest.mark.parametrize('change', ['writable','foreign','hardlink','fifo','special'])
def test_unsafe_runtime_denied(tree, change):
    root, file = tree
    if change == 'writable':
        file.chmod(0o777)
    elif change == 'foreign':
        os.chown(file, 65534, 65534)
    elif change == 'hardlink':
        os.link(file, root/'extra')
    elif change == 'fifo':
        os.mkfifo(root/'extra')
    else:
        file.chmod(0o4755)
    with pytest.raises((PermissionError, ValueError)):
        measure(tree)


def test_byte_budget(tree, monkeypatch):
    monkeypatch.setattr(runtime, 'MAX_BYTES', 2)
    with pytest.raises(ValueError, match='budget'):
        measure(tree)


def test_revoked_before_completion(tree):
    calls = []
    def authorize():
        calls.append(1)
        if len(calls) > 1:
            raise PermissionError('revoked')
    with pytest.raises(PermissionError, match='revoked'):
        runtime.runtime_digest(tree[0], authorize=authorize)


@pytest.mark.parametrize('value', [None, '', 'a'*63, 'A'*64, True, 123, ['a'*64]])
def test_runtime_approval_required(value):
    with pytest.raises(PermissionError, match='Approved runtime digest'):
        runtime.require_runtime_approval(value)


def test_valid_approved_runtime_digest():
    assert runtime.require_runtime_approval('a'*64) == 'a'*64
