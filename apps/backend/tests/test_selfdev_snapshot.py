from hashlib import sha256

import pytest

from nexus import selfdev_snapshot as snapshot
from nexus.selfdev_validation_plan import CHECKS


@pytest.fixture
def case(tmp_path):
    source = tmp_path / 'source'
    destination = tmp_path / 'workspaces'
    destination.mkdir(mode=0o700)
    name = 'apps/backend/nexus/main.py'
    file = source / name
    file.parent.mkdir(parents=True)
    data = b'raise RuntimeError("never execute")'
    file.write_bytes(data)
    class Guardian:
        def require(self, action):
            assert action == snapshot.ACTION
    return source, destination, {name: sha256(data).hexdigest()}, Guardian()


def prepare(case):
    source, destination, manifest, guardian = case
    return snapshot.prepare_source_workspaces(source, destination, manifest, guardian=guardian)


def test_independent_fresh_copies(case):
    source, _, manifest, _ = case
    name = next(iter(manifest))
    result = prepare(case)
    assert set(result) == {c.name for c in CHECKS}
    originals = (source / name).read_bytes()
    assert all((path / name).read_bytes() == originals for path in result.values())
    assert len({(path / name).stat().st_ino for path in result.values()}) == 6
    (result['python-tests'] / name).write_bytes(b'changed')
    assert (result['vitest'] / name).read_bytes() == originals
    assert (source / name).read_bytes() == originals
    assert set(result.values()).isdisjoint(prepare(case).values())


def test_changed_source(case):
    source, _, manifest, _ = case
    (source / next(iter(manifest))).write_bytes(b'changed')
    with pytest.raises(ValueError, match='differs'):
        prepare(case)


def test_symlink_source(case):
    source, _, manifest, _ = case
    file = source / next(iter(manifest))
    file.rename(file.with_suffix('.bak'))
    file.symlink_to(file.with_suffix('.bak'))
    with pytest.raises(OSError):
        prepare(case)


def test_budget(case, monkeypatch):
    monkeypatch.setattr(snapshot, 'MAX_TOTAL_BYTES', 1)
    with pytest.raises(ValueError, match='budget'):
        prepare(case)


@pytest.mark.parametrize('name', ['apps/backend/.env', 'apps/desktop/node_modules/a.js', 'apps/backend/../secret'])
def test_reject_private_paths(case, name):
    source, destination, _, guardian = case
    with pytest.raises(ValueError):
        prepare((source, destination, {name: 'a' * 64}, guardian))
    assert not list(destination.iterdir())


def test_guardian_denied(case):
    source, destination, manifest, guardian = case
    def deny(action):
        raise PermissionError(action)
    guardian.require = deny
    with pytest.raises(PermissionError):
        prepare(case)
    assert not list(destination.iterdir())


def test_unsafe_destination(case):
    case[1].chmod(0o755)
    with pytest.raises(PermissionError):
        prepare(case)
