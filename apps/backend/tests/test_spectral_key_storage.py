import os
import stat

import pytest

from nexus.spectral_key_protection import ENVELOPE_SIZE, HEADER_SIZE, MAGIC
from nexus.spectral_key_storage import load_envelope, store_envelope

FINGERPRINT = "ab" * 32
ENVELOPE = (MAGIC + b"x" * (HEADER_SIZE - len(MAGIC) - 32)
            + bytes.fromhex(FINGERPRINT) + b"y" * (ENVELOPE_SIZE - HEADER_SIZE))


@pytest.fixture
def root(tmp_path):
    directory = tmp_path / "keys"
    directory.mkdir(mode=0o700)
    return directory


def test_round_trip(root):
    store_envelope(root, FINGERPRINT, ENVELOPE)
    assert load_envelope(root, FINGERPRINT) == ENVELOPE
    assert stat.S_IMODE((root / (FINGERPRINT + ".key")).stat().st_mode) == 0o600
    assert len(list(root.iterdir())) == 1


def test_no_overwrite(root):
    store_envelope(root, FINGERPRINT, ENVELOPE)
    with pytest.raises(FileExistsError):
        store_envelope(root, FINGERPRINT, ENVELOPE[:-1] + b"z")
    assert load_envelope(root, FINGERPRINT) == ENVELOPE
    assert len(list(root.iterdir())) == 1


@pytest.mark.parametrize("fingerprint", ["../bad", "AB" * 32, "a" * 63, None])
def test_invalid_fingerprint(root, fingerprint):
    with pytest.raises(ValueError):
        store_envelope(root, fingerprint, ENVELOPE)
    with pytest.raises(ValueError):
        load_envelope(root, fingerprint)
    assert not list(root.iterdir())


@pytest.mark.parametrize("envelope", [b"", ENVELOPE + b"x", b"X" + ENVELOPE[1:],
                                      ENVELOPE[:HEADER_SIZE - 32] + b"z" * 32 + ENVELOPE[HEADER_SIZE:]])
def test_invalid_envelope(root, envelope):
    with pytest.raises(ValueError):
        store_envelope(root, FINGERPRINT, envelope)
    assert not list(root.iterdir())


def test_insecure_directory(root):
    root.chmod(0o755)
    with pytest.raises(PermissionError):
        store_envelope(root, FINGERPRINT, ENVELOPE)


def test_symlink_directory(root):
    alias = root.parent / "alias"
    alias.symlink_to(root, target_is_directory=True)
    with pytest.raises(OSError):
        store_envelope(alias, FINGERPRINT, ENVELOPE)


def test_symlink_destination(root):
    target = root.parent / "outside"
    target.write_bytes(b"untouched")
    (root / (FINGERPRINT + ".key")).symlink_to(target)
    with pytest.raises(FileExistsError):
        store_envelope(root, FINGERPRINT, ENVELOPE)
    with pytest.raises(OSError):
        load_envelope(root, FINGERPRINT)
    assert target.read_bytes() == b"untouched"


def test_insecure_file(root):
    store_envelope(root, FINGERPRINT, ENVELOPE)
    (root / (FINGERPRINT + ".key")).chmod(0o644)
    with pytest.raises(PermissionError):
        load_envelope(root, FINGERPRINT)


def test_hard_link(root):
    store_envelope(root, FINGERPRINT, ENVELOPE)
    os.link(root / (FINGERPRINT + ".key"), root / "alias")
    with pytest.raises(PermissionError):
        load_envelope(root, FINGERPRINT)


def test_fifo(root):
    os.mkfifo(root / (FINGERPRINT + ".key"), 0o600)
    with pytest.raises(PermissionError):
        load_envelope(root, FINGERPRINT)


def test_fsync_failure_before_publication(root, monkeypatch):
    def fail(_fd):
        raise OSError("simulated disk error")
    monkeypatch.setattr(os, "fsync", fail)
    with pytest.raises(OSError):
        store_envelope(root, FINGERPRINT, ENVELOPE)
    assert not list(root.iterdir())
