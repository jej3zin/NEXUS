import pytest

from nexus.selfdev_dependency_preflight import missing_dependencies


@pytest.fixture
def paths(tmp_path):
    rootfs, workspace = tmp_path / 'runtime', tmp_path / 'workspace'
    rootfs.mkdir()
    workspace.mkdir()
    return dict(rootfs=rootfs, workspace=workspace)


def file(root, name, executable=False):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('not executed')
    path.chmod(0o700 if executable else 0o600)
    return path


def test_python_virtual_absolute_symlink(paths):
    root, workspace = paths.values()
    for name in ('pyproject.toml', 'uv.lock', '.venv/pyvenv.cfg'):
        file(workspace, 'apps/backend/' + name)
    file(root, 'usr/bin/python', executable=True)
    python = workspace / 'apps/backend/.venv/bin/python'
    python.parent.mkdir()
    python.symlink_to('/usr/bin/python')
    assert missing_dependencies('python-tests', **paths) == ()
    (workspace / 'apps/backend/uv.lock').unlink()
    assert missing_dependencies('python-tests', **paths) == ('/workspace/apps/backend/uv.lock',)


def test_host_absolute_path_not_followed(paths):
    _, workspace = paths.values()
    python = workspace / 'apps/backend/.venv/bin/python'
    python.parent.mkdir(parents=True)
    python.symlink_to('/usr/bin/python3')
    assert '/workspace/apps/backend/.venv/bin/python' in missing_dependencies('python-tests', **paths)


@pytest.mark.parametrize('name,script', [('typescript', 'tsc'), ('vitest', 'vitest'), ('vite-build', 'vite')])
def test_frontend_relative_symlink(paths, name, script):
    root, workspace = paths.values()
    for marker in ('package.json', 'package-lock.json'):
        file(workspace, 'apps/desktop/' + marker)
    file(root, 'usr/bin/node', executable=True)
    target = file(workspace, 'apps/desktop/node_modules/tool/cli.js', executable=True)
    command = workspace / ('apps/desktop/node_modules/.bin/' + script)
    command.parent.mkdir()
    command.symlink_to('../tool/cli.js')
    assert missing_dependencies(name, **paths) == ()
    target.chmod(0o600)
    assert missing_dependencies(name, **paths) == ('/workspace/apps/desktop/node_modules/.bin/' + script,)


@pytest.mark.parametrize('name', ['rust-check', 'rust-tests'])
def test_rust_requires_local_cache(paths, name):
    root, workspace = paths.values()
    for marker in ('Cargo.toml', 'Cargo.lock'):
        file(workspace, 'apps/desktop/src-tauri/' + marker)
    for tool in ('cargo', 'rustc'):
        file(root, 'usr/bin/' + tool, executable=True)
    assert missing_dependencies(name, **paths) == ('/workspace/.cargo-cache',)
    (workspace / '.cargo-cache').mkdir()
    assert missing_dependencies(name, **paths) == ()


def test_loop_and_transient_mount(paths):
    root, workspace = paths.values()
    python = workspace / 'apps/backend/.venv/bin/python'
    python.parent.mkdir(parents=True)
    python.symlink_to('python')
    assert '/workspace/apps/backend/.venv/bin/python' in missing_dependencies('python-tests', **paths)
    python.unlink()
    file(root, 'tmp/python', executable=True)
    python.symlink_to('/tmp/python')
    assert '/workspace/apps/backend/.venv/bin/python' in missing_dependencies('python-tests', **paths)


def test_unknown_command(paths):
    with pytest.raises(ValueError):
        missing_dependencies('shell', **paths)
