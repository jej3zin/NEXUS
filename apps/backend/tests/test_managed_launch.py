import importlib.util
import sqlite3
from pathlib import Path

import pytest
from nexus.managed_guardian import guardian_root

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('managed_launcher', ROOT / 'scripts/local-ci/launch-managed.py')
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)
SHA = 'a' * 40


@pytest.fixture
def layout(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts/local-ci'))
    from release_integrity import tree_digest
    root = tmp_path / 'managed'
    security = tmp_path / 'security'
    release = root / 'releases' / SHA
    state = root / 'state' / SHA
    for directory in (root, security, root / 'releases', release, root / 'state', state,
                      state / 'nexus', state / 'nexus/foundation'):
        directory.mkdir(mode=0o700)
    with sqlite3.connect(security / 'guardian.db') as db:
        db.execute('CREATE TABLE guardian_state(id INTEGER, stopped INTEGER)')
        db.execute('INSERT INTO guardian_state VALUES(1,0)')
        db.execute('CREATE TABLE guardian_audit(id INTEGER, action TEXT, decision TEXT)')
    (security / 'guardian.db').chmod(0o600)
    for path, data in ((security / 'migration.lock', b'1'),
                       (release / 'approved-release', (SHA + '\n').encode())):
        path.write_bytes(data)
        path.chmod(0o600)
    for name in ('apps/backend/.venv/bin/python', 'apps/desktop/src-tauri/target/release/nexus-desktop'):
        executable = release / name
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_text('#!/bin/sh\nexit 0\n')
        executable.chmod(0o700)
    approvals = root / 'approvals'
    approvals.mkdir(mode=0o700)
    digest = approvals / (SHA + '.sha256')
    digest.write_text(tree_digest(release) + '\n')
    digest.chmod(0o600)
    (root / 'current').symlink_to('releases/' + SHA)
    return root, security, release, state


@pytest.mark.parametrize('component', ['backend', 'desktop'])
def test_launch_selected(layout, monkeypatch, component):
    root, security, release, state = layout
    monkeypatch.setenv('PYTHONPATH', '/unexpected')
    cwd, argv, env = launcher.launch_plan(root, security, component)
    assert cwd == release / ('apps/' + component)
    assert Path(argv[0]).is_relative_to(release)
    assert env['XDG_DATA_HOME'] == str(state)
    assert env['NEXUS_GUARDIAN_ROOT'] == str(security)
    assert 'PYTHONPATH' not in env
    monkeypatch.setenv('NEXUS_GUARDIAN_ROOT', str(security))
    assert guardian_root(state / 'nexus/foundation') == security


def test_pending_blocks_launch(layout):
    root, security, _, _ = layout
    (root / 'pending-install.json').touch()
    with pytest.raises(RuntimeError, match='recovery'):
        launcher.launch_plan(root, security, 'backend')


def test_unapproved_release(layout):
    root, security, release, _ = layout
    (release / 'approved-release').write_text('wrong')
    with pytest.raises(PermissionError):
        launcher.launch_plan(root, security, 'desktop')


def test_invalid_pointer(layout):
    root, security, _, _ = layout
    (root / 'current').unlink()
    (root / 'current').symlink_to('/tmp')
    with pytest.raises(ValueError):
        launcher.launch_plan(root, security, 'backend')


def test_missing_guardian(layout, monkeypatch):
    root, security, _, state = layout
    (security / 'guardian.db').unlink()
    monkeypatch.setenv('NEXUS_GUARDIAN_ROOT', str(security))
    with pytest.raises(FileNotFoundError):
        guardian_root(state / 'nexus/foundation')
    with pytest.raises(FileNotFoundError):
        launcher.launch_plan(root, security, 'backend')


def test_guardian_inside_rollback_rejected(layout, monkeypatch):
    _, _, _, state = layout
    monkeypatch.setenv('NEXUS_GUARDIAN_ROOT', str(state / 'security'))
    with pytest.raises(ValueError):
        guardian_root(state / 'nexus/foundation')


def test_standard_layout(layout, monkeypatch):
    _, _, _, state = layout
    monkeypatch.delenv('NEXUS_GUARDIAN_ROOT', raising=False)
    assert guardian_root(state / 'nexus/foundation') == state / 'nexus/security'


def test_modified_artifact_blocks_launch(layout):
    root, security, release, _ = layout
    (release / 'apps/desktop/src-tauri/target/release/nexus-desktop').write_text('changed')
    with pytest.raises(PermissionError, match='integrity mismatch'):
        launcher.launch_plan(root, security, 'desktop')


def test_missing_external_digest_blocks_launch(layout):
    root, security, _, _ = layout
    (root / 'approvals' / (SHA + '.sha256')).unlink()
    with pytest.raises(FileNotFoundError):
        launcher.launch_plan(root, security, 'backend')


def test_stop_marker_blocks_direct_launch(layout):
    root, security, _, _ = layout
    (security / 'guardian.db.guardian-stop').touch()
    with pytest.raises(PermissionError, match='persistent marker'):
        launcher.launch_plan(root, security, 'backend')
