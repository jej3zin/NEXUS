from concurrent.futures import ThreadPoolExecutor
import stat
from threading import Barrier

import pytest

from nexus.local_credentials import backend_credential, fingerprint, rotate_token


def test_rotation_excludes_running_backend(tmp_path):
    root = tmp_path / "foundation"
    with backend_credential(root) as first, backend_credential(root) as second:
        assert first == second
        with pytest.raises(RuntimeError):
            rotate_token(root)
    marker = rotate_token(root)
    with backend_credential(root) as new:
        assert new != first and fingerprint(new) == marker
        assert stat.S_IMODE((root / "api-token").stat().st_mode) == 0o600


def test_first_start_is_consistent_across_clients(tmp_path):
    root = tmp_path / "foundation"
    barrier = Barrier(2)
    def run(_):
        barrier.wait(timeout=5)
        with backend_credential(root) as token:
            barrier.wait(timeout=5)
            return token
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert len(set(executor.map(run, range(2)))) == 1


def test_linked_token_is_rejected(tmp_path):
    root = tmp_path / "foundation"
    with backend_credential(root):
        pass
    target = root / "api-token"
    alias = tmp_path / "outside"
    alias.hardlink_to(target)
    with pytest.raises(PermissionError):
        rotate_token(root)
    assert alias.read_bytes() == target.read_bytes()


def test_profile_cannot_host_two_independent_guardians(tmp_path):
    with backend_credential(tmp_path, serving=True):
        with pytest.raises(BlockingIOError), backend_credential(tmp_path, serving=True):
            pass
    with backend_credential(tmp_path, serving=True):
        pass


def test_old_native_client_is_rejected_after_rotation(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nexus.main import app
    from nexus.local_credentials import data_root
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        first_instance = app.state.core.guardian.instance
        old = {"Authorization": "Bearer " + app.state.token}
        assert client.get("/health", headers=old).status_code == 200
        with pytest.raises(RuntimeError):
            rotate_token(data_root())
    rotate_token(data_root())
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert app.state.core.guardian.instance != first_instance
        assert client.get("/health", headers=old).status_code == 401
        assert client.get("/health", headers={"Authorization":"Bearer "+app.state.token}).status_code == 200
