from pathlib import Path
import pytest
from update_settings import read_mode, set_mode, discovery_gate


def test_default_offline(tmp_path):
    root = tmp_path / 'config'
    assert read_mode(root) == 'supervised'
    assert discovery_gate(root) is None
    assert discovery_gate(root, network=True) == 'network_denied'
    assert not root.exists()


@pytest.mark.parametrize('mode', ['disabled', 'manual', 'supervised', 'autonomous'])
def test_modes(tmp_path, mode):
    root = tmp_path / 'config'
    set_mode(root, mode)
    assert read_mode(root) == mode
    assert (root / 'mode').stat().st_mode & 0o777 == 0o600
    expected = {'disabled':'disabled','manual':'manual_required'}.get(mode)
    assert discovery_gate(root) == expected
    assert discovery_gate(root, manual=True) == ('disabled' if mode == 'disabled' else None)
    assert not (root / 'allow-network').exists()


def test_network_revocation(tmp_path):
    root = tmp_path / 'config'
    set_mode(root, 'autonomous')
    marker = root / 'allow-network'
    marker.touch(mode=0o600)
    assert discovery_gate(root, network=True) is None
    marker.unlink()
    assert discovery_gate(root, network=True) == 'network_denied'


def test_invalid_mode(tmp_path):
    root = tmp_path / 'config'
    set_mode(root, 'manual')
    (root / 'mode').write_text('invalid')
    with pytest.raises(ValueError):
        discovery_gate(root)
    with pytest.raises(ValueError):
        set_mode(root, 'supervised')


def test_reject_symlink(tmp_path):
    root = tmp_path / 'config'
    set_mode(root, 'supervised')
    outside = tmp_path / 'outside'
    outside.write_text('manual')
    (root / 'mode').unlink()
    (root / 'mode').symlink_to(outside)
    with pytest.raises(OSError):
        discovery_gate(root)
    assert outside.read_text() == 'manual'


def test_reject_unsafe_network_marker(tmp_path):
    root = tmp_path / 'config'
    set_mode(root, 'supervised')
    marker = root / 'allow-network'
    marker.touch()
    marker.chmod(0o666)
    with pytest.raises(PermissionError):
        discovery_gate(root, network=True)
