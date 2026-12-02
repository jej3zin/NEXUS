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
