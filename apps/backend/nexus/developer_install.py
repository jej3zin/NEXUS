"""Private, recoverable installation of reviewed native applications.

Installed bytes stay inert (0600) in managed state: backup restores data,
not executable permissions. Activation/execution is a separate operation.
Removal atomically retires the whole verified directory, not unknown files.
"""
import json
import os
from pathlib import Path
import tempfile

from nexus.developer_access import managed_operation
from nexus.developer_build import MAX_ARTIFACT, fingerprint
from nexus.developer_import import _sync_directory
from nexus.developer_native_build import verify_native, elf_arch
from nexus.developer_patch import NAME, SHA, digest
from nexus.developer_sandbox import workspace_lock
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

INSTALL_ACTION = "developer.install.native"
REMOVE_ACTION = "developer.uninstall.native"


def verify_installed(directory, expected_receipt):
    directory = Path(directory)
    _canonical(directory, True)
    _canonical(directory / "receipt.json")
    raw = _read(directory, "receipt.json", 1024**2)
    if digest(raw) != expected_receipt:
        raise PermissionError("Installation receipt digest mismatch")
    doc = json.loads(raw)
    if (not isinstance(doc, dict) or doc.get("version") != 1
            or doc.get("kind") != "private-native-install"
            or doc.get("activation") != "not-authorized"
            or {p.name for p in directory.iterdir()} != {"program", "receipt.json"}):
        raise ValueError("Unexpected installation metadata or files")
    if (doc.get("program") != fingerprint(directory, "program")
            or (directory / "program").stat().st_mode & 0o111
            or doc.get("architecture") != elf_arch(_read(directory, "program", MAX_ARTIFACT))):
        raise ValueError("Installed artifact mismatch")
    return doc


def _build(directory, expected_manifest):
    manifest = verify_native(directory, expected_manifest)
    data = _read(directory, "program", MAX_ARTIFACT)
    if manifest["artifacts"]["program"] != {"bytes": len(data), "sha256": digest(data)}:
        raise PermissionError("Native build changed")
    return manifest, data


def install_native(root, guardian, build_name, expected_manifest, target_name, *, confirm):
    if (not all(isinstance(n, str) and NAME.fullmatch(n) for n in (build_name, target_name))
            or not isinstance(expected_manifest, str) or not SHA.fullmatch(expected_manifest)):
        raise ValueError("Invalid installation identity")
    root = Path(root)
    builds = root / "developer-builds"
    installed = root / "developer-installed"
    original, target = builds / build_name, installed / target_name
    with managed_operation(root, guardian, approval_action=INSTALL_ACTION) as check, workspace_lock(builds):
        manifest, binary = _build(original, expected_manifest)
        scope = (f"install-native:{build_name}:{expected_manifest}:"
                 f"{manifest['commit_sha']}:{digest(binary)}:{target_name}")
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit installation confirmation required")
        check()
        token = guardian.approve(INSTALL_ACTION, scope)
        guardian.require(INSTALL_ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        installed.mkdir(mode=0o700, exist_ok=True)
        _canonical(installed, True)
        _sync_directory(root)
        with workspace_lock(installed):
            if os.path.lexists(target):
                raise FileExistsError("Installation already exists")
            manager, state = root.parents[3], root.parents[1]
            _canonical(manager, True)
            with tempfile.TemporaryDirectory(prefix=".developer-install-", dir=manager) as temp:
                stage = Path(temp) / "installed"
                stage.mkdir(mode=0o700)
                _write(stage, "program", binary)
                doc = {"version": 1, "kind": "private-native-install",
                       "name": target_name, "workspace": manifest["workspace"],
                       "commit_sha": manifest["commit_sha"], "architecture": manifest["architecture"],
                       "build": build_name, "build_manifest_sha256": expected_manifest,
                       "program": manifest["artifacts"]["program"], "activation": "not-authorized"}
                encoded = (json.dumps(doc, sort_keys=True) + "\n").encode()
                receipt_sha = digest(encoded)
                _write(stage, "receipt.json", encoded)
                verify_installed(stage, receipt_sha)
                if _build(original, expected_manifest) != (manifest, binary):
                    raise PermissionError("Build changed during installation")
                inventory(state, prepared=(stage, target.relative_to(state).as_posix()))
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Installation already exists")
                    os.rename(stage, target)
                    _sync_directory(installed)
                check()
                return {**doc, "receipt_sha256": receipt_sha, "state": "installed-inactive"}


def uninstall_native(root, guardian, target_name, expected_receipt, *, confirm):
    """Remove the active registration by moving verified bytes to private retirement.

    No recursive deletion, no execution, no external package manager.
    An interrupted operation before rename leaves the installation intact.
    An interruption after rename leaves the complete retired installation.
    """
    if (not isinstance(target_name, str) or not NAME.fullmatch(target_name)
            or not isinstance(expected_receipt, str) or not SHA.fullmatch(expected_receipt)):
        raise ValueError("Invalid removal identity")
    root = Path(root)
    installed, retired = root / "developer-installed", root / "developer-retired"
    target = installed / target_name
    with managed_operation(root, guardian, approval_action=REMOVE_ACTION) as check, workspace_lock(installed):
        doc = verify_installed(target, expected_receipt)
        if doc.get("name") != target_name:
            raise ValueError("Installation name mismatch")
        destination = retired / (target_name + "-" + expected_receipt)
        scope = f"uninstall-native:{target_name}:{expected_receipt}:{doc['commit_sha']}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit removal confirmation required")
        check()
        token = guardian.approve(REMOVE_ACTION, scope)
        guardian.require(REMOVE_ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        retired.mkdir(mode=0o700, exist_ok=True)
        _canonical(retired, True)
        _sync_directory(root)
        with workspace_lock(retired):
            if os.path.lexists(destination):
                raise FileExistsError("Retirement destination already exists")
            # Moving the directory does not increase the number or size of
            # payload files. Check budget including retirement infrastructure.
            inventory(root.parents[1])
            if verify_installed(target, expected_receipt) != doc:
                raise PermissionError("Installation changed during removal")
            with guardian.authorized_publication(epoch, ("developer.execute",)):
                check()
                if os.path.lexists(destination):
                    raise FileExistsError("Retirement destination already exists")
                os.rename(target, destination)
                _sync_directory(retired)
                _sync_directory(installed)
            check()
            return {"name": target_name, "commit_sha": doc["commit_sha"],
                    "receipt_sha256": expected_receipt, "state": "retired",
                    "retirement": destination.name}
