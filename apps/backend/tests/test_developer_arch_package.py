import gzip
import hashlib
import io
import json
import tarfile

import pytest

from nexus import developer_arch_package as arch


@pytest.fixture
def package_fixture(tmp_path, monkeypatch):
    data = tmp_path / "foundation"
    data.mkdir(mode=0o700)
    (data / "developer-exports").mkdir(mode=0o700)
    head = "a"*40
    binary = b"fixture bytes; not an executable"
    receipt = {"artifact": {"bytes": len(binary), "sha256": hashlib.sha256(binary).hexdigest()}}
    _, _, filename = arch.package_identity("Sample", head)
    raw = arch.package_tar("Sample", head, binary)
    monkeypatch.setattr(arch, "expected_package", lambda *a: (receipt, filename, raw))
    return data, head, receipt, filename, raw


def test_arch_layout(package_fixture):
    _, head, _, filename, raw = package_fixture
    name, version, _ = arch.package_identity("Sample", head)
    assert filename.endswith(".pkg.tar.gz")
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        assert set(tar.getnames()) == {"usr", "usr/bin", ".PKGINFO", "usr/bin/"+name}
        assert tar.getmember("usr/bin/"+name).mode == 0o755
        metadata = tar.extractfile(".PKGINFO").read().decode()
        assert f"pkgname = {name}\n" in metadata and f"pkgver = {version}\n" in metadata
        assert "depend = glibc\n" in metadata


def test_arch_roundtrip_and_no_overwrite(package_fixture):
    data, head, receipt, filename, raw = package_fixture
    result = arch.create_package(data, "Sample", head, receipt, lambda: None)
    target = arch.package_target(data, "Sample", head)
    assert arch.verify_package(target, receipt, filename, raw)["package_sha256"] == result["package_sha256"]
    with pytest.raises(ValueError, match="already exists"):
        arch.create_package(data, "Sample", head, receipt, lambda: None)


def test_arch_rejects_modified_package(package_fixture):
    data, head, receipt, filename, raw = package_fixture
    arch.create_package(data, "Sample", head, receipt, lambda: None)
    target = arch.package_target(data, "Sample", head)
    (target / filename).write_bytes(gzip.compress(raw + b"extra"))
    with pytest.raises(ValueError, match="content mismatch"):
        arch.verify_package(target, receipt, filename, raw)


def test_arch_rejects_changed_approval(package_fixture):
    data, head, receipt, filename, raw = package_fixture
    with pytest.raises(ValueError, match="changed after approval"):
        arch.create_package(data, "Sample", head, {}, lambda: None)
    assert not arch.package_target(data, "Sample", head).exists()


def test_arch_identity_distinguishes_case():
    head = "a"*40
    assert arch.package_identity("Sample", head) != arch.package_identity("sample", head)
    with pytest.raises(ValueError):
        arch.package_identity("../escape", head)


def test_arch_rejects_binary_mutation(tmp_path):
    path = tmp_path / "program"
    path.write_bytes(b"data")
    assert arch.binary_bytes(path, {"bytes":4,"sha256":hashlib.sha256(b"data").hexdigest()}) == b"data"
    with pytest.raises(ValueError, match="changed"):
        arch.binary_bytes(path, {"bytes":4,"sha256":"0"*64})
