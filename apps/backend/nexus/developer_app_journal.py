"""Independent package intent journal, without transaction authority.

The journal is outside versioned Foundation state, not outside the host
filesystem. It does not prove or provide system snapshot/rollback capability.
"""
import json
import os
from pathlib import Path
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_app_recovery import (encoded, validate_plan, validate_inventory,
                                         reconcile_inventory, verify_recovery)
from nexus.developer_recovery_signature import verify_attestation
from nexus.developer_apps import database_source, inventory_command
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest
from nexus.developer_sandbox import _execute_command, workspace_lock, MAX_OUTPUT
from nexus.developer_workspace import OID
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write

PREPARE_ACTION = "developer.apps.journal.prepare"
OBSERVE_ACTION = "developer.apps.journal.observe"
MAX_RECORDS = 64
MAX_RECEIPT = 1024**2


def identity(name, sha):
    if (not isinstance(name, str) or not NAME.fullmatch(name)
            or not isinstance(sha, str) or not SHA.fullmatch(sha)):
        raise ValueError("Invalid package journal identity")


def journal_root(root, *, create=False):
    manager = Path(root).parents[3]
    _canonical(manager, True)
    directory = manager / "developer-app-journal"
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
        _sync_directory(manager)
    _canonical(directory, True)
    return directory


def verify_intent(directory, expected):
    directory = Path(directory)
    _canonical(directory, True)
    if {p.name for p in directory.iterdir()} != {"intent.json", "inventory.txt"}:
        raise ValueError("Unexpected package intent files")
    for path in directory.iterdir():
        _canonical(path)
    raw = _read(directory, "intent.json", MAX_RECEIPT)
    if digest(raw) != expected:
        raise PermissionError("Package intent digest mismatch")
    doc = json.loads(raw)
    if (not isinstance(doc, dict) or doc.get("version") != 1
            or doc.get("kind") != "package-intent"
            or doc.get("state") != "prepared"
            or doc.get("transaction_started") is not False
            or doc.get("authorization_to_execute") is not False
            or doc.get("system_snapshot_verified") is not False):
        raise ValueError("Invalid package intent")
    identity(doc["name"], doc["recovery_receipt_sha256"])
    identity(doc["recovery"], doc["recovery_receipt_sha256"])
    if not isinstance(doc.get("release_sha"), str) or not OID.fullmatch(doc["release_sha"]):
        raise ValueError("Invalid journal release identity")
    if (doc.get("prior_attestation") is None) != (doc.get("prior_attestation_sha256") is None):
        raise ValueError("Incomplete prior signature evidence identity")
    if doc.get("prior_attestation_sha256") is not None:
        identity(doc["prior_attestation"], doc["prior_attestation_sha256"])
    row = validate_plan(doc["plan"], doc["plan_sha256"])
    if (row["installed_version"] is not None) != (doc.get("prior_attestation_sha256") is not None):
        raise ValueError("Prior package signature evidence required")
    validate_inventory(doc["plan"], _read(directory, "inventory.txt", MAX_OUTPUT).decode())
    return doc


def _query(check, directory):
    before = database_source()
    result = _execute_command(inventory_command(), directory, check,
                              time.monotonic() + 30, artifact=False)
    check()
    if result["exit_code"]:
        raise ValueError("Package journal inventory query failed")
    if database_source() != before:
        raise PermissionError("System package database changed during query")
    return result["log"], before


def prepare_intent(root, guardian, name, recovery_name, expected_recovery, *,
                   attestation_name=None, expected_attestation=None, confirm):
    identity(name, expected_recovery)
    identity(recovery_name, expected_recovery)
    if (attestation_name is None) != (expected_attestation is None):
        raise ValueError("Complete prior signature evidence identity required")
    if attestation_name is not None:
        identity(attestation_name, expected_attestation)
    root = Path(root)
    records = root / "developer-app-recovery"
    original = records / recovery_name
    with managed_operation(root, guardian, approval_action=PREPARE_ACTION) as check, workspace_lock(records):
        recovered = verify_recovery(original, expected_recovery)
        if recovered.get("name") != recovery_name:
            raise ValueError("Recovery name mismatch")
        if recovered["prior_package"] is not None:
            if attestation_name is None:
                raise PermissionError("Prior package signature evidence required")
            attestation = root / "developer-app-signatures" / attestation_name
            proof = verify_attestation(attestation, expected_attestation, original, expected_recovery)
            if proof.get("name") != attestation_name:
                raise ValueError("Attestation name mismatch")
        else:
            if attestation_name is not None:
                raise ValueError("New installation has no prior package")
            attestation = proof = None
        scope = f"apps-intent:{name}:{expected_recovery}:{expected_attestation or 'none'}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit journal preparation confirmation required")
        check()
        token = guardian.approve(PREPARE_ACTION, scope)
        guardian.require(PREPARE_ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        journal = journal_root(root, create=True)
        target = journal / ("intent-" + name)
        with workspace_lock(journal):
            if os.path.lexists(target):
                raise FileExistsError("Package intent already exists")
            if len(list(journal.iterdir())) >= MAX_RECORDS + 1:
                raise ValueError("Package journal capacity exceeded")
            with tempfile.TemporaryDirectory(prefix=".package-intent-", dir=journal.parent) as temp:
                temporary = Path(temp)
                stage = temporary / "record"
                stage.mkdir(mode=0o700)
                log, before = _query(check, temporary)
                validate_inventory(recovered["plan"], log)
                if verify_recovery(original, expected_recovery) != recovered:
                    raise PermissionError("Recovery evidence changed")
                if attestation is not None and verify_attestation(
                        attestation, expected_attestation, original, expected_recovery) != proof:
                    raise PermissionError("Prior signature evidence changed")
                doc = {"version": 1, "kind": "package-intent", "name": name,
                       "release_sha": root.parents[1].name, "state": "prepared",
                       "recovery": recovery_name, "recovery_receipt_sha256": expected_recovery,
                       "prior_attestation": attestation_name,
                       "prior_attestation_sha256": expected_attestation,
                       "plan": recovered["plan"], "plan_sha256": recovered["plan_sha256"],
                       "transaction_started": False, "authorization_to_execute": False,
                       "system_snapshot_verified": False}
                receipt = encoded(doc)
                receipt_sha = digest(receipt)
                _write(stage, "intent.json", receipt)
                _write(stage, "inventory.txt", log.encode())
                verify_intent(stage, receipt_sha)
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if database_source() != before or os.path.lexists(target):
                        raise PermissionError("Package intent publication conflict")
                    os.rename(stage, target)
                    _sync_directory(journal)
                check()
                return {**doc, "intent_sha256": receipt_sha}


def verify_observation(directory, expected, intent_directory, expected_intent):
    directory = Path(directory)
    _canonical(directory, True)
    if {p.name for p in directory.iterdir()} != {"observation.json", "inventory.txt"}:
        raise ValueError("Unexpected package observation files")
    for path in directory.iterdir():
        _canonical(path)
    raw = _read(directory, "observation.json", MAX_RECEIPT)
    if digest(raw) != expected:
        raise PermissionError("Package observation digest mismatch")
    doc = json.loads(raw)
    intent = verify_intent(intent_directory, expected_intent)
    current = _read(directory, "inventory.txt", MAX_OUTPUT).decode()
    original = _read(intent_directory, "inventory.txt", MAX_OUTPUT).decode()
    comparison = reconcile_inventory(intent["plan"], original, current)
    if (not isinstance(doc, dict) or doc.get("version") != 1
            or doc.get("kind") != "package-observation"
            or doc.get("intent_sha256") != expected_intent
            or doc.get("name") != intent["name"]
            or doc.get("inventory_sha256") != digest(current.encode())
            or doc.get("comparison") != comparison
            or doc.get("transaction_verified") is not False
            or doc.get("authorization_to_execute") is not False):
        raise ValueError("Invalid package observation")
    return doc


def observe_intent(root, guardian, name, expected_intent, *, confirm):
    identity(name, expected_intent)
    root = Path(root)
    with managed_operation(root, guardian, approval_action=OBSERVE_ACTION) as check:
        journal = journal_root(root)
        original = journal / ("intent-" + name)
        target = journal / ("observation-" + name)
        with workspace_lock(journal):
            intent = verify_intent(original, expected_intent)
            if intent["name"] != name:
                raise ValueError("Intent name mismatch")
            if os.path.lexists(target):
                raise FileExistsError("Package observation already exists")
            if len(list(journal.iterdir())) >= MAX_RECORDS + 1:
                raise ValueError("Package journal capacity exceeded")
            scope = f"apps-observe:{name}:{expected_intent}"
            check()
            if confirm(scope) is not True:
                raise PermissionError("Explicit package observation confirmation required")
            check()
            token = guardian.approve(OBSERVE_ACTION, scope)
            guardian.require(OBSERVE_ACTION, scope=scope, approval=token)
            check()
            epoch = guardian.epoch
            with tempfile.TemporaryDirectory(prefix=".package-observation-", dir=journal.parent) as temp:
                temporary = Path(temp)
                stage = temporary / "record"
                stage.mkdir(mode=0o700)
                current, before = _query(check, temporary)
                original_log = _read(original, "inventory.txt", MAX_OUTPUT).decode()
                comparison = reconcile_inventory(intent["plan"], original_log, current)
                doc = {"version": 1, "kind": "package-observation", "name": name,
                       "intent_sha256": expected_intent,
                       "inventory_sha256": digest(current.encode()), "comparison": comparison,
                       "transaction_verified": False, "authorization_to_execute": False}
                receipt = encoded(doc)
                receipt_sha = digest(receipt)
                _write(stage, "observation.json", receipt)
                _write(stage, "inventory.txt", current.encode())
                verify_observation(stage, receipt_sha, original, expected_intent)
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if database_source() != before or os.path.lexists(target):
                        raise PermissionError("Package observation publication conflict")
                    os.rename(stage, target)
                    _sync_directory(journal)
                check()
                return {**doc, "observation_sha256": receipt_sha}
