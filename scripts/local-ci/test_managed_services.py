import sqlite3
from types import SimpleNamespace
import pytest
import managed_services as m

SHA = 'a' * 40


@pytest.fixture
def layout(tmp_path):
    root = tmp_path / 'managed'
    security = tmp_path / 'security'
    state = root / 'state' / SHA / 'nexus/foundation'
    for directory in (root, security, root / 'state', root / 'state' / SHA, state.parent, state):
        directory.mkdir(mode=0o700)
    (root / 'current').symlink_to('releases/' + SHA)
    (security / 'migration.lock').write_bytes(b'1')
    (security / 'migration.lock').chmod(0o600)
    path = security / 'guardian.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE guardian_state(id INTEGER, stopped INTEGER)')
        db.execute('INSERT INTO guardian_state VALUES(1,0)')
        db.execute('CREATE TABLE guardian_audit(id INTEGER, action TEXT, decision TEXT)')
    path.chmod(0o600)
    return root, security, state


@pytest.fixture
def service(monkeypatch):
    calls, active = [], set()
    def control(action, *units):
        calls.append((action, *units))
        if action == 'start':
            active.update(units)
        elif action == 'stop':
            active.difference_update(units)
        return SimpleNamespace(returncode=int(action == 'is-active' and units[0] not in active))
    monkeypatch.setattr(m, 'systemctl', control)
    monkeypatch.setattr(m, 'healthy', lambda state, sha: True)
    return calls, active


def test_start(layout, service):
    root, security, _ = layout
    calls, active = service
    m.start(root, security)
    assert active == {m.BACKEND, m.DESKTOP}
    assert calls.index(('start', m.BACKEND)) < calls.index(('start', m.DESKTOP))


def test_backend_only(layout, service):
    root, security, _ = layout
    m.start(root, security, desktop=False)
    assert service[1] == {m.BACKEND}


def test_pending_blocks_start(layout, service):
    root, security, _ = layout
    (root / 'pending-install.json').touch()
    with pytest.raises(RuntimeError, match='recovery'):
        m.start(root, security)
    assert not service[0]


def test_install_lock_blocks_start(layout, service):
    root, security, _ = layout
    with m.lifecycle_lock(root), pytest.raises(BlockingIOError):
        m.start(root, security)
    assert not service[0]


def test_timeout_stops_services(layout, service, monkeypatch):
    root, security, _ = layout
    monkeypatch.setattr(m, 'healthy', lambda *args: False)
    with pytest.raises(TimeoutError):
        m.start(root, security, timeout=0)
    assert not service[1]
    assert service[0][-1] == ('stop', m.DESKTOP, m.BACKEND)


def test_revocation_stops_services(layout, service, monkeypatch):
    root, security, _ = layout
    def revoke(*args):
        with sqlite3.connect(security / 'guardian.db') as db:
            db.execute("INSERT INTO guardian_audit VALUES(1,'guardian.stop','allow')")
        return True
    monkeypatch.setattr(m, 'healthy', revoke)
    with pytest.raises(PermissionError, match='revoked'):
        m.start(root, security)
    assert not service[1]
    assert ('start', m.DESKTOP) not in service[0]


def test_running_refused(layout, service):
    root, security, _ = layout
    service[1].add(m.BACKEND)
    with pytest.raises(RuntimeError, match='already active'):
        m.start(root, security)
    assert service[1] == {m.BACKEND}


def test_health_identity(layout, monkeypatch):
    _, _, state = layout
    token = state / 'api-token'
    token.write_text('a' * 64)
    token.chmod(0o600)
    class Connection:
        def __init__(self, host, port, timeout):
            assert host == '127.0.0.1' and port == 8765
        def request(self, method, path, headers):
            assert headers['Authorization'] == 'Bearer ' + 'a'*64
        def getresponse(self):
            return SimpleNamespace(status=200, read=lambda n: b'{"status":"ok","database":"ok","release_sha":"' + SHA.encode() + b'"}')
        def close(self):
            pass
    monkeypatch.setattr(m.http.client, 'HTTPConnection', Connection)
    assert m.healthy(state, SHA)
    assert not m.healthy(state, 'b'*40)


def test_missing_token_waits_for_backend(layout):
    _, _, state = layout
    assert not m.healthy(state, SHA)


def test_marker_blocks_start_before_systemctl(layout, service):
    root, security, _ = layout
    (security / 'guardian.db.guardian-stop').touch()
    with pytest.raises(PermissionError, match='persistent marker'):
        m.start(root, security)
    assert not service[0]


def test_resume_generation_revokes_startup(layout, service, monkeypatch):
    root, security, _ = layout
    def revoke(*args):
        with sqlite3.connect(security / 'guardian.db') as db:
            db.execute("INSERT INTO guardian_audit VALUES(1,'guardian.resume','allow')")
        return True
    monkeypatch.setattr(m, 'healthy', revoke)
    with pytest.raises(PermissionError, match='revoked'):
        m.start(root, security)
    assert not service[1]


def test_locked_start_rejects_stale_generation(layout, service):
    root, security, _ = layout
    with m.lifecycle_lock(root), pytest.raises(PermissionError, match='revoked'):
        m.start_locked(root, security, expected_generation=99)
    assert not service[0]


def test_locked_start_uses_existing_lock(layout, service):
    root, security, _ = layout
    with m.lifecycle_lock(root):
        m.start_locked(root, security, expected_generation=0, expected_sha=SHA)
    assert service[1] == {m.BACKEND, m.DESKTOP}


def test_desktop_graphics_workaround_is_service_local():
    from pathlib import Path
    here = Path(__file__).resolve().parent
    desktop = (here / "nexus-managed-desktop.service").read_text()
    backend = (here / "nexus-managed-backend.service").read_text()
    for setting in ("Environment=NEXUS_WEBKIT_SOFTWARE=1",
                    "Environment=WEBKIT_DISABLE_DMABUF_RENDERER=1"):
        assert desktop.splitlines().count(setting) == 1
        assert setting not in backend
    assert "Environment=GDK_BACKEND=" not in desktop
