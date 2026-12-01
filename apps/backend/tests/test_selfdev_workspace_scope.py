from hashlib import sha256
import os

import pytest

from nexus.selfdev_workspace_scope import verify_workspace_scope
from nexus.selfdev_dependency_manifest import PREFIXES


@pytest.fixture
def case(tmp_path):
    name = 'apps/backend/nexus/example.py'
    source = tmp_path/name
    source.parent.mkdir(parents=True)
    source.write_bytes(b'x = 1\n')
    return tmp_path, {name:sha256(source.read_bytes()).hexdigest()}, source


def check(case, category='backend', authorize=lambda: None):
    verify_workspace_scope(case[0], category, case[1], authorize=authorize)


@pytest.mark.parametrize('category', tuple(PREFIXES))
def test_only_expected_source_and_category_dependencies(case, category):
    root, _, _ = case
    deps = root/PREFIXES[category]
    deps.mkdir(parents=True)
    (deps/'package').write_bytes(b'catalog checked separately')
    check(case,category)


@pytest.mark.parametrize('extra',['conftest.py','apps/backend/sitecustomize.py','apps/backend/.env',
                                  'apps/desktop/node_modules/package','apps/backend/extra/empty'])
def test_unlisted_entries_denied(case, extra):
    path = case[0]/extra
    path.parent.mkdir(parents=True,exist_ok=True)
    if extra.endswith('empty'):
        path.mkdir()
    else:
        path.write_text('extra')
    with pytest.raises(ValueError,match='Unexpected'):
        check(case)


def test_source_link_denied(case):
    root, _, source = case
    original = root/'original'
    source.rename(original)
    source.symlink_to(original)
    with pytest.raises(ValueError):
        check(case)


def test_hardlink_denied(case):
    root, _, source = case
    os.link(source,root/'hardlink')
    with pytest.raises(ValueError):
        check(case)


def test_dependency_root_symlink_denied(case):
    (case[0]/PREFIXES['backend']).symlink_to(case[2].parent)
    with pytest.raises(ValueError):
        check(case)


def test_missing_source_denied(case):
    case[2].unlink()
    with pytest.raises(ValueError,match='Missing'):
        check(case)


def test_revocation_before_return(case):
    calls=[]
    def authorize():
        calls.append(1)
        if len(calls)>1:
            raise PermissionError('revoked')
    with pytest.raises(PermissionError):
        check(case,authorize=authorize)
