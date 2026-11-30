import pytest
import subprocess
import shutil
from nexus.developer_native_build import package_native
from nexus.developer_install import install_native, uninstall_native, install_target, verify_installed, receipt_for, source_build

@pytest.fixture
def native_install_fixture(tmp_path):
    if not shutil.which('cc'):
        pytest.skip('C compiler unavailable')
    data = tmp_path / 'foundation'
    data.mkdir(mode=0o700)
    exports = data / 'developer-exports'
    exports.mkdir(mode=0o700)
    head = 'a'*40
    source = exports / ('sample-native-' + head)
    source.mkdir(mode=0o700)
    subprocess.run(['cc', '-x', 'c', '-o', str(source/'program'), '-'], input=b'int main(void){return 0;}\n', check=True, timeout=10)
    manifest = package_native(source, 'sample', head, 'b'*40, 'fixture cc', '')
    return data, source, head, receipt_for('sample', head, manifest)

def test_install_roundtrip(native_install_fixture):
    data, source, head, receipt = native_install_fixture
    installed = install_native(data, 'sample', head, receipt, lambda: None)
    target = install_target(data, 'sample', head)
    assert verify_installed(target, 'sample', head) == receipt
    assert installed['path'] == str(target/'program')
    assert (target/'program').read_bytes() == (source/'program').read_bytes()
    assert uninstall_native(data, 'sample', head, receipt, lambda: None)['state'] == 'removed'
    assert not target.exists() and (source/'program').exists()

def test_install_no_overwrite(native_install_fixture):
    data, source, head, receipt = native_install_fixture
    install_native(data, 'sample', head, receipt, lambda: None)
    with pytest.raises(ValueError, match='already exists'):
        install_native(data, 'sample', head, receipt, lambda: None)

def test_install_changed_receipt(native_install_fixture):
    data, source, head, receipt = native_install_fixture
    with pytest.raises(ValueError, match='changed after confirmation'):
        install_native(data, 'sample', head, dict(receipt, architecture='wrong'), lambda: None)
    assert not install_target(data, 'sample', head).exists()

def test_install_rejects_tampered_build(native_install_fixture):
    data, source, head, receipt = native_install_fixture
    (source/'build.log').write_text('changed')
    with pytest.raises(ValueError, match='digest mismatch'):
        install_native(data, 'sample', head, receipt, lambda: None)

def test_uninstall_preserves_unexpected_files(native_install_fixture):
    data, source, head, receipt = native_install_fixture
    install_native(data, 'sample', head, receipt, lambda: None)
    target = install_target(data, 'sample', head)
    (target/'notes').write_text('keep')
    with pytest.raises(ValueError, match='Unexpected installed files'):
        uninstall_native(data, 'sample', head, receipt, lambda: None)
    assert (target/'notes').read_text() == 'keep'

def test_install_rejects_symlink_root(native_install_fixture):
    data, source, head, receipt = native_install_fixture
    (data/'developer-installed').symlink_to(source, target_is_directory=True)
    with pytest.raises(PermissionError):
        install_native(data, 'sample', head, receipt, lambda: None)

def test_install_cancellation(native_install_fixture):
    data, source, head, receipt = native_install_fixture
    calls = 0
    def check():
        nonlocal calls
        calls += 1
        if calls >= 2:
            raise PermissionError('stopped')
    with pytest.raises(PermissionError):
        install_native(data, 'sample', head, receipt, check)
    assert not install_target(data, 'sample', head).exists()
