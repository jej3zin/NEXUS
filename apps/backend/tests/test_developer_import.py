"""Managed source import: synthetic archives, real Guardian and private state."""
import hashlib
import io
import json
import os
import tarfile

import pytest

from nexus.developer_import import IMPORT_ACTION, MAX_FILE, stage_import
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile


@pytest.fixture
def importer(profile, tmp_path):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({IMPORT_ACTION})))
    return root, owner, guardian, tmp_path / "source.tar"


def archive(path, entries):
    with tarfile.open(path, "w") as tar:
        for name, kind, data in entries:
            info = tarfile.TarInfo(name)
            info.mode = 0o777
            info.type = kind
            if kind == tarfile.REGTYPE:
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            else:
                if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
                    info.linkname = "outside"
                tar.addfile(info)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(importer, digest, *, name="fixture", confirm=lambda scope: True):
    root, _, guardian, path = importer
    return stage_import(root, guardian, name, path, digest, confirm=confirm)


def test_prepared_source_is_not_a_workspace(importer):
    root, _, guardian, path = importer
    digest = archive(path, [("src/main.py", tarfile.REGTYPE, b"print('fixture')\n")])
    scopes = []
    receipt = invoke(importer, digest, confirm=lambda scope: scopes.append(scope) or True)
    target = root / "source-imports/fixture"
    assert scopes == ["source-import:fixture:" + digest]
    assert receipt == json.loads((target / "receipt.json").read_text())
    assert receipt["archive_sha256"] == digest and receipt["state"] == "prepared"
    assert receipt["executable"] is False and receipt["files"] == 1
    assert receipt["manifest"] == [{"path": "src/main.py", "bytes": len(b"print(\'fixture\')\n"),
                                    "sha256": hashlib.sha256(b"print(\'fixture\')\n").hexdigest()}]
    assert (target / "source/src/main.py").read_bytes() == b"print('fixture')\n"
    assert (target / "source/src/main.py").stat().st_mode & 0o777 == 0o600
    assert not (target / "source/.git").exists()
    assert not (root / "workspaces").exists()
    assert not guardian.approvals
    with pytest.raises(FileExistsError):
        invoke(importer, digest)
    assert (target / "receipt.json").is_file()


@pytest.mark.parametrize("entry", [
    ("../outside", tarfile.REGTYPE, b"x"),
    ("/outside", tarfile.REGTYPE, b"x"),
    ("a/.GiT/config", tarfile.REGTYPE, b"x"),
    ("a/./b", tarfile.REGTYPE, b"x"),
    ("a//b", tarfile.REGTYPE, b"x"),
    ("alias", tarfile.SYMTYPE, b""),
    ("hard", tarfile.LNKTYPE, b""),
    ("device", tarfile.FIFOTYPE, b""),
    ("big", tarfile.REGTYPE, b"x" * (MAX_FILE + 1)),
])
def test_invalid_archive_never_publishes(importer, entry):
    root, _, _, path = importer
    digest = archive(path, [("valid", tarfile.REGTYPE, b"ok"), entry])
    with pytest.raises(ValueError):
        invoke(importer, digest)
    directory = root / "source-imports"
    assert not (directory / "fixture").exists()
    assert not list(root.parents[3].glob(".developer-import-*"))


def test_duplicate_entry_denied(importer):
    root, _, _, path = importer
    digest = archive(path, [("same", tarfile.REGTYPE, b"a"), ("same", tarfile.REGTYPE, b"b")])
    with pytest.raises(ValueError):
        invoke(importer, digest)
    assert not (root / "source-imports/fixture").exists()


def test_digest_and_confirmation_are_required(importer):
    root, _, _, path = importer
    digest = archive(path, [("source", tarfile.REGTYPE, b"a")])
    with pytest.raises(PermissionError, match="digest mismatch"):
        invoke(importer, "0" * 64, confirm=lambda scope: pytest.fail("wrong digest"))
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(importer, digest, confirm=lambda scope: False)
    assert not (root / "source-imports").exists()


def test_revocation_during_confirmation(importer):
    root, owner, _, path = importer
    digest = archive(path, [("source", tarfile.REGTYPE, b"a")])

    def revoke(scope):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True

    with pytest.raises(PermissionError):
        invoke(importer, digest, confirm=revoke)
    assert not (root / "source-imports").exists()


def test_symlink_archive_refused(importer):
    root, _, _, path = importer
    real = path.with_name("real.tar")
    digest = archive(real, [("source", tarfile.REGTYPE, b"a")])
    path.symlink_to(real)
    with pytest.raises(OSError):
        invoke(importer, digest)
    assert not (root / "source-imports").exists()


def test_revocation_during_extraction_never_publishes(importer, monkeypatch):
    from nexus import developer_import
    root, owner, _, path = importer
    digest = archive(path, [("source", tarfile.REGTYPE, b"a")])
    original = developer_import.unpack_source

    def revoke(data, destination, check):
        result = original(data, destination, check)
        owner.set_stopped(True)
        return result

    monkeypatch.setattr(developer_import, "unpack_source", revoke)
    with pytest.raises(PermissionError):
        invoke(importer, digest)
    assert not (root / "source-imports/fixture").exists()
    assert not list(root.parents[3].glob(".developer-import-*"))


def test_import_rejects_excessive_project_without_publishing(importer):
    from nexus.local_update_state import inventory
    root, _, _, path = importer
    digest = archive(path, [(f"file{i}.py", tarfile.REGTYPE, b"x") for i in range(256)])
    with pytest.raises(ValueError, match="inventory limit"):
        invoke(importer, digest)
    assert not (root / "source-imports/fixture").exists()
    assert not list(root.parents[3].glob(".developer-import-*"))
    inventory(root.parents[1])


@pytest.mark.parametrize("name", ["guardian.db", "nested/migration.lock", "a.guardian-control",
                                 "nested/a\\\\b"])
def test_import_rejects_paths_incompatible_with_backup(importer, name):
    root, _, _, path = importer
    digest = archive(path, [(name, tarfile.REGTYPE, b"x")])
    with pytest.raises((PermissionError, ValueError)):
        invoke(importer, digest)
    assert not (root / "source-imports/fixture").exists()
    assert not list(root.parents[3].glob(".developer-import-*"))


def test_import_survives_real_managed_backup_and_recovery(importer):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    from nexus.local_update_release import selected
    root, owner, _, path = importer
    digest = archive(path, [("src/main.py", tarfile.REGTYPE, b"fixture"), 
                            ("empty", tarfile.DIRTYPE, b"")])
    receipt = invoke(importer, digest)
    state = root.parents[1]
    manager = root.parents[3]
    candidate = Candidate(state.name, "b" * 40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    security_before = owner.path.read_bytes()
    result = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))
    target = result["state"]
    relative = "nexus/foundation/source-imports/fixture"
    assert inventory(target) == (files, dirs)
    assert json.loads((target / relative / "receipt.json").read_text()) == receipt
    assert (target / relative / "source/src/main.py").read_bytes() == b"fixture"
    assert (target / relative / "source/empty").is_dir()
    assert selected(manager) == candidate.base_sha
    assert owner.path.read_bytes() == security_before
    assert (root / "source-imports/fixture/source/src/main.py").read_bytes() == b"fixture"


@pytest.mark.parametrize("mask",[0o022,0o000])
def test_implicit_nested_archive_directories_are_private(importer,mask):
    root,_,_,path=importer
    digest=archive(path,[
        ("apps/backend/nexus/module.py",tarfile.REGTYPE,b"fixture\n"),
        ("apps/desktop/src",tarfile.DIRTYPE,b""),
        ("apps/desktop/src/module.ts",tarfile.REGTYPE,b"fixture\n"),
    ])
    previous=os.umask(mask)
    try:
        result=invoke(importer,digest)
    finally:
        os.umask(previous)
    assert result["files"]==2 and result["executable"] is False
    source=root/"source-imports/fixture/source"
    for entry in source.rglob("*"):
        assert entry.stat().st_mode & 0o777 == (0o700 if entry.is_dir() else 0o600)
    assert (source/"apps/backend/nexus/module.py").read_bytes()==b"fixture\n"


def test_private_parents_rejects_existing_unsafe_directory(tmp_path):
    from nexus.developer_import import private_parents
    root=tmp_path/"staging"
    root.mkdir(mode=0o700)
    unsafe=root/"unsafe"
    unsafe.mkdir(mode=0o700)
    unsafe.chmod(0o755)
    with pytest.raises(PermissionError):
        private_parents(root,("unsafe","child"),lambda:None)
    assert not (unsafe/"child").exists()
    assert unsafe.stat().st_mode & 0o777 == 0o755


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_import_specific_policy_required(importer, monkeypatch, replacement, phase):
    root, _, guardian, *_ = importer
    sha = archive(importer[3], [("main.py", tarfile.REGTYPE, b"fixture\n")])
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(IMPORT_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(name, **kwargs):
            require(name, **kwargs)
            if name == IMPORT_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(importer, sha, confirm=confirm)
    assert not (root / "source-imports/fixture").exists()
