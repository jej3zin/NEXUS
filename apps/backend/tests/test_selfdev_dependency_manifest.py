from hashlib import sha256
import os

import pytest

from nexus import selfdev_dependency_manifest as deps

DIGEST = sha256(b'package').hexdigest()


@pytest.fixture
def case(tmp_path):
    root = tmp_path / deps.PREFIXES['frontend']
    root.mkdir(parents=True)
    (root / 'bin').mkdir()
    (root / 'bin/tool').write_bytes(b'package')
    (root / 'bin/tool').chmod(0o700)
    (root / 'link').symlink_to('bin/tool')
    return tmp_path, root, {'bin': 'd', 'bin/tool': 'f:' + DIGEST + ':x', 'link': 'l:bin/tool'}


def verify(case):
    deps.verify_dependencies(case[0], 'frontend', case[2], authorize=lambda: None)


def test_exact_inventory(case):
    verify(case)


@pytest.mark.parametrize('change', ['extra','missing','modified','mode','link','hardlink','fifo'])
def test_reject_unreviewed_tree(case, change):
    _, root, entries = case
    tool = root / 'bin/tool'
    if change == 'extra':
        (root / 'extra').touch()
    elif change == 'missing':
        tool.unlink()
    elif change == 'modified':
        tool.write_bytes(b'changed')
    elif change == 'mode':
        tool.chmod(0o600)
    elif change == 'link':
        (root / 'link').unlink()
        (root / 'link').symlink_to('/etc/passwd')
    elif change == 'hardlink':
        os.link(tool, root.parent / 'other')
    else:
        tool.unlink()
        os.mkfifo(tool)
    with pytest.raises(ValueError):
        verify(case)


def test_budget(case, monkeypatch):
    monkeypatch.setattr(deps, 'MAX_BYTES', 1)
    with pytest.raises(ValueError):
        verify(case)


def test_no_host_symlink_traversal(case):
    _, root, entries = case
    (root / 'link').unlink()
    (root / 'link').symlink_to('../outside')
    entries['link'] = 'l:../outside'
    with pytest.raises(ValueError):
        verify(case)


def test_catalog_lock_binding():
    manifest = {lock: DIGEST for lock in deps.LOCKS.values()}
    catalog = {group: {'lock_sha256': DIGEST, 'entries': {'file': 'f:'+DIGEST+':-'}} for group in deps.PREFIXES}
    assert set(deps.parse_catalog(catalog, manifest)) == set(deps.PREFIXES)
    manifest[deps.LOCKS['frontend']] = '0'*64
    with pytest.raises(ValueError):
        deps.parse_catalog(catalog, manifest)


def test_python_runtime_symlink_is_not_read_on_host(tmp_path):
    root = tmp_path / deps.PREFIXES['backend']
    root.mkdir(parents=True)
    (root / 'python').symlink_to('/usr/bin/python3.12')
    deps.verify_dependencies(tmp_path, 'backend', {'python':'l:/usr/bin/python3.12'}, authorize=lambda: None)


def test_revocation_during_inventory(case, monkeypatch):
    clock = iter(range(100))
    monkeypatch.setattr(deps, 'monotonic', lambda: next(clock))
    calls = []
    def authorize():
        calls.append(1)
        if len(calls) == 2:
            raise PermissionError('Revoked')
    with pytest.raises(PermissionError):
        deps.verify_dependencies(case[0], 'frontend', case[2], authorize=authorize)
