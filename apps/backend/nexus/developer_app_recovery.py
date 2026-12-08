"""Durable, non-executable recovery evidence for one reviewed package plan.

Not a filesystem snapshot, signature verification of the old package, or
authorization to transact. Never writes to the host package database.
"""
import json
import os
from pathlib import Path
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_app_plan import cache_input, validate_request, PROTECTED
from nexus.developer_apps import database_source, inventory_command, parse_inventory
from nexus.developer_build import compiler_boundary, fingerprint
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest
from nexus.developer_sandbox import _execute_command, workspace_lock, MAX_OUTPUT
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.apps.recovery.prepare"
MAX_RECEIPT = 1024**2


def encoded(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def validate_plan(plan, expected):
    if not isinstance(plan, dict) or not isinstance(expected, str) or not SHA.fullmatch(expected):
        raise ValueError("Invalid package plan identity")
    body = {k: v for k, v in plan.items() if k != "plan_sha256"}
    raw = encoded(body)
    if len(raw) > MAX_RECEIPT or digest(raw) != expected or plan.get("plan_sha256") != expected:
        raise PermissionError("Package plan digest mismatch")
    if (body.get("version") != 1 or body.get("provider") != "pacman"
            or body.get("read_only") is not True or body.get("network") != "disabled"
            or body.get("transaction_executed") is not False
            or body.get("authorization_to_execute") is not False):
        raise ValueError("Not a read-only Pacman plan")
    operation, target = body.get("operation"), body.get("target")
    validate_request(operation, target, body.get("package_sha256"))
    if operation == "install":
        if body.get("signature_verified") is not True or body.get("trust") != "explicit-pinned-key":
            raise PermissionError("Signed installation preview required")
    if operation == "install":
        from nexus.developer_app_signature import FINGERPRINT
        for key in ("signature_sha256", "public_key_sha256"):
            if not isinstance(body.get(key), str) or not SHA.fullmatch(body[key]):
                raise ValueError("Invalid signed plan evidence")
        for key in ("approved_primary_fingerprint", "signer_fingerprint"):
            if not isinstance(body.get(key), str) or not FINGERPRINT.fullmatch(body[key]):
                raise ValueError("Invalid signed plan fingerprint")
    for key in ("inventory_sha256", "query_sha256"):
        if not isinstance(body.get(key), str) or not SHA.fullmatch(body[key]):
            raise ValueError("Invalid plan evidence digest")
    rows = body.get("packages")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("Exactly one package target required")
    row = rows[0]
    if set(row) != {"name", "version", "installed_version"}:
        raise ValueError("Invalid plan package fields")
    name, version, previous = row["name"], row["version"], row["installed_version"]
    for value in (version, previous):
        if value is not None:
            if not isinstance(name, str) or not isinstance(value, str):
                raise ValueError("Invalid package version")
            if parse_inventory(f"{name} {value}\n") != [{"name": name, "version": value}]:
                raise ValueError("Invalid package identity")
    if version is None or name in PROTECTED or (operation == "remove" and
            (name != target or previous != version)):
        raise PermissionError("Unsupported recovery target")
    if operation == "install" and previous == version:
        raise ValueError("Same-version reinstall recovery not supported")
    return row


def validate_inventory(plan, raw):
    if not isinstance(raw, str) or digest(raw.encode()) != plan["inventory_sha256"]:
        raise PermissionError("Package inventory differs from reviewed plan")
    installed = {r["name"]: r["version"] for r in parse_inventory(raw)}
    row = plan["packages"][0]
    if installed.get(row["name"]) != row["installed_version"]:
        raise PermissionError("Prior package version differs from reviewed plan")
    return installed


def reconcile_inventory(plan, before, after):
    """Compare full version inventories; cannot establish filesystem health."""
    if not isinstance(plan, dict):
        raise ValueError("Invalid package plan identity")
    validate_plan(plan, plan.get("plan_sha256"))
    original = validate_inventory(plan, before)
    current = {r["name"]: r["version"] for r in parse_inventory(after)}
    expected = dict(original)
    row = plan["packages"][0]
    if plan["operation"] == "remove":
        expected.pop(row["name"])
    else:
        expected[row["name"]] = row["version"]
    status = ("unchanged" if current == original else
              "expected-versions" if current == expected else "unexpected-versions")
    return {"status": status, "filesystem_verified": False,
            "changed": sorted(name for name in original.keys() | current.keys()
                              if original.get(name) != current.get(name))}


def verify_recovery(directory, expected_receipt):
    directory = Path(directory)
    _canonical(directory, True)
    _canonical(directory / "receipt.json")
    raw = _read(directory, "receipt.json", MAX_RECEIPT)
    if digest(raw) != expected_receipt:
        raise PermissionError("Recovery receipt digest mismatch")
    doc = json.loads(raw)
    if (not isinstance(doc, dict) or doc.get("kind") != "package-recovery-evidence"
            or doc.get("version") != 1 or doc.get("authorization_to_execute") is not False
            or doc.get("rollback_verified") is not False):
        raise ValueError("Invalid recovery receipt")
    plan = doc["plan"]
    row = validate_plan(plan, doc["plan_sha256"])
    _canonical(directory / "inventory.txt")
    validate_inventory(plan, _read(directory, "inventory.txt", MAX_OUTPUT).decode("utf-8"))
    names = {"receipt.json", "inventory.txt"}
    prior = doc.get("prior_package")
    if row["installed_version"] is None:
        if prior is not None or doc.get("strategy") != "review-removal":
            raise ValueError("Unexpected prior package")
    else:
        names.add("prior-package")
        if (not isinstance(prior, dict) or doc.get("strategy") != "review-reinstall"
                or prior.get("name") != row["name"]
                or prior.get("version") != row["installed_version"]
                or prior.get("signature_verified") is not False
                or prior.get("artifact") != fingerprint(directory, "prior-package")):
            raise ValueError("Prior package integrity mismatch")
    if {p.name for p in directory.iterdir()} != names:
        raise ValueError("Unexpected recovery files")
    return doc


def prepare_recovery(root, guardian, name, plan, expected_plan, *, prior_filename=None,
                     prior_sha=None, confirm):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("Invalid recovery name")
    # Freeze the reviewed plan before any callback can mutate caller data.
    if not isinstance(plan, dict):
        raise ValueError("Invalid package plan identity")
    plan = json.loads(encoded(plan))
    row = validate_plan(plan, expected_plan)
    if row["installed_version"] is not None:
        validate_request("install", prior_filename, prior_sha)
    elif prior_filename is not None or prior_sha is not None:
        raise ValueError("New installation has no prior package")
    root = Path(root)
    records = root / "developer-app-recovery"
    target = records / name
    with managed_operation(root, guardian, approval_action=ACTION) as check:
        before = database_source()
        scope = f"apps-recovery:{name}:{expected_plan}:{prior_filename or 'none'}:{prior_sha or 'none'}"
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit recovery preparation confirmation required")
        check()
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        records.mkdir(mode=0o700, exist_ok=True)
        _canonical(records, True)
        _sync_directory(root)
        with workspace_lock(records):
            if os.path.lexists(target):
                raise FileExistsError("Recovery destination already exists")
            manager, state = root.parents[3], root.parents[1]
            _canonical(manager, True)
            with tempfile.TemporaryDirectory(prefix=".developer-app-recovery-", dir=manager) as temp:
                temporary = Path(temp)
                stage = temporary / "record"
                stage.mkdir(mode=0o700)
                deadline = time.monotonic() + 30
                result = _execute_command(inventory_command(), temporary, check, deadline, artifact=False)
                if result["exit_code"]:
                    raise ValueError("Recovery inventory query failed")
                validate_inventory(plan, result["log"])
                _write(stage, "inventory.txt", result["log"].encode())
                prior = None
                if row["installed_version"] is not None:
                    raw = cache_input(prior_filename, prior_sha)
                    source, scratch = temporary / "package", temporary / "scratch"
                    source.mkdir(mode=0o700)
                    scratch.mkdir(mode=0o700)
                    _write(source, prior_filename, raw)
                    probe = (*compiler_boundary(source, scratch, artifact=False),
                             "/usr/bin/pacman", "--config", "/dev/null",
                             "--dbpath", "/tmp", "--logfile", "/tmp/pacman.log",
                             "-Qp", "/workspace/" + prior_filename)
                    query = _execute_command(probe, temporary, check, deadline, artifact=False)
                    if query["exit_code"] or query["log"].strip() != f"{row['name']} {row['installed_version']}":
                        raise ValueError("Cached prior package identity mismatch")
                    if cache_input(prior_filename, prior_sha) != raw:
                        raise PermissionError("Prior package changed during recovery preparation")
                    _write(stage, "prior-package", raw)
                    prior = {"filename": prior_filename, "name": row["name"],
                             "version": row["installed_version"], "artifact": fingerprint(stage, "prior-package"),
                             "signature_verified": False}
                check()
                if database_source() != before:
                    raise PermissionError("System package database changed during recovery preparation")
                doc = {"version": 1, "kind": "package-recovery-evidence", "name": name,
                       "plan": plan, "plan_sha256": expected_plan, "prior_package": prior,
                       "strategy": "review-reinstall" if prior else "review-removal",
                       "rollback_verified": False, "authorization_to_execute": False}
                receipt = encoded(doc)
                receipt_sha = digest(receipt)
                _write(stage, "receipt.json", receipt)
                verify_recovery(stage, receipt_sha)
                inventory(state, prepared=(stage, target.relative_to(state).as_posix()))
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if database_source() != before or os.path.lexists(target):
                        raise PermissionError("Recovery publication conflict")
                    os.rename(stage, target)
                    _sync_directory(records)
                check()
                return {**doc, "receipt_sha256": receipt_sha}
