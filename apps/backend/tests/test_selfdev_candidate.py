from hashlib import sha256
import os

import pytest

from nexus import selfdev_candidate as candidate
from nexus.selfdev_startup_integrity import inspect_manifest


@pytest.fixture
def case(tmp_path, monkeypatch):
    source, destination = tmp_path/'source', tmp_path/'destination'
    source.mkdir()
    destination.mkdir(mode=0o700)
    name = 'apps/backend/nexus/example.py'
    other = 'apps/backend/tests/test_example.py'
    contents = {name: b'x = 1\n', other: b'assert True\n'}
    for path, data in contents.items():
        file = source/path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    uid = os.getuid() or 1000
    if os.getuid() == 0:
        os.chown(destination, uid, uid)
        monkeypatch.setattr(candidate.os, 'getuid', lambda: uid)
        monkeypatch.setattr(candidate.os, 'getresuid', lambda: (uid,)*3)
    class Guard:
        def require(self, action):
            assert action == candidate.ACTION
    return Guard(), dict(source=source, destination=destination,
                         manifest={p:sha256(data).hexdigest() for p,data in contents.items()},
                         allowed_paths={name}, edits=[dict(path=name, before='x = 1', after='x = 2')]), name, other


def build(case):
    guard, inputs, _, _ = case
    return candidate.materialize_candidate(guard, **inputs)


def test_build_isolated_candidate(case):
    _, inputs, name, other = case
    result = build(case)
    assert (result['root']/name).read_bytes() == b'x = 2\n'
    assert (result['root']/other).read_bytes() == b'assert True\n'
    assert (inputs['source']/name).read_bytes() == b'x = 1\n'
    assert result['paths'] == [name]
    assert result['manifest'][other] == inputs['manifest'][other]
    assert result['manifest_sha256'] != result['base_manifest_sha256']
    assert inspect_manifest(result['root'], result['manifest'])['all_listed_files_match']
    assert result['revision'] is None and not result['executed'] and not result['approved']
    assert build(case)['root'] != result['root']


@pytest.mark.parametrize('change', ['unknown_path', 'outside_scope', 'duplicate', 'empty', 'unchanged', 'missing', 'extra_field', 'nul'])
def test_invalid_edits_denied(case, change):
    _, inputs, name, other = case
    edit = inputs['edits'][0]
    if change == 'unknown_path':
        edit['path'] = 'apps/backend/unknown.py'
    elif change == 'outside_scope':
        edit['path'] = other
    elif change == 'duplicate':
        inputs['edits'].append(dict(edit))
    elif change == 'empty':
        edit['before'] = ''
    elif change == 'unchanged':
        edit['after'] = edit['before']
    elif change == 'missing':
        edit['before'] = 'absent'
    elif change == 'extra_field':
        edit['command'] = 'execute'
    else:
        edit['after'] = '\x00'
    with pytest.raises((ValueError, PermissionError)):
        build(case)
    assert (inputs['source']/name).read_bytes() == b'x = 1\n'


def test_overlapping_matches_rejected(case):
    _, inputs, name, _ = case
    data = b'aaa'
    (inputs['source']/name).write_bytes(data)
    inputs['manifest'][name] = sha256(data).hexdigest()
    inputs['edits'][0].update(before='aa', after='b')
    with pytest.raises(ValueError, match='exactly once'):
        build(case)


def test_tampered_source_rejected(case):
    _, inputs, _, other = case
    (inputs['source']/other).write_bytes(b'changed')
    with pytest.raises(ValueError, match='manifest'):
        build(case)


def test_source_symlink_denied(case):
    _, inputs, name, other = case
    path = inputs['source']/name
    path.unlink()
    path.symlink_to(inputs['source']/other)
    with pytest.raises(OSError):
        build(case)


def test_budget_denied(case, monkeypatch):
    monkeypatch.setattr(candidate, 'MAX_EDIT_BYTES', 2)
    with pytest.raises(ValueError, match='budget'):
        build(case)


def test_revocation_before_return(case):
    guard, _, _, _ = case
    calls = []
    def require(action):
        calls.append(action)
        if len(calls) == 4:
            raise PermissionError('revoked')
    guard.require = require
    with pytest.raises(PermissionError, match='revoked'):
        build(case)


def test_non_source_extension_denied(case):
    _, inputs, _, _ = case
    name = 'apps/backend/uv.lock'
    inputs['manifest'][name] = '0'*64
    inputs['allowed_paths'].add(name)
    inputs['edits'][0]['path'] = name
    with pytest.raises(PermissionError):
        build(case)
