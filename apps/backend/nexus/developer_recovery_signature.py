"""Independent signed attestation of a preserved recovery package.

The attestation preserves public verification inputs, not host trust or
permission to reinstall. The original recovery receipt remains immutable.
"""
import json
import os
from pathlib import Path
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_app_recovery import verify_recovery, encoded
from nexus.developer_app_signature import (validate_trust, verify_pinned_signature,
                                          FINGERPRINT, MAX_KEY, MAX_SIGNATURE)
from nexus.developer_build import MAX_ARTIFACT
from nexus.developer_import import _sync_directory
from nexus.developer_patch import NAME, SHA, digest
from nexus.developer_sandbox import _execute_command, workspace_lock
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write
from nexus.local_update_state import inventory

ACTION = "developer.apps.recovery.signature"
MAX_RECEIPT = 1024**2


def prior_input(directory, expected_receipt, recovery_name):
    doc = verify_recovery(directory, expected_receipt)
    if doc.get("name") != recovery_name or doc.get("strategy") != "review-reinstall":
        raise ValueError("Recovery has no matching prior package")
    prior = doc["prior_package"]
    raw = _read(directory, "prior-package", MAX_ARTIFACT)
    if prior["artifact"] != {"bytes": len(raw), "sha256": digest(raw)}:
        raise PermissionError("Prior package changed")
    return doc, raw


def verify_attestation(directory, expected, recovery_directory, expected_recovery):
    """Check historical evidence integrity, not current cryptographic trust."""
    directory, recovery_directory = Path(directory), Path(recovery_directory)
    _canonical(directory, True)
    if {p.name for p in directory.iterdir()} != {"receipt.json", "public.key", "package.sig"}:
        raise ValueError("Unexpected signature evidence files")
    for path in directory.iterdir():
        _canonical(path)
    receipt = _read(directory, "receipt.json", MAX_RECEIPT)
    if digest(receipt) != expected:
        raise PermissionError("Signature evidence receipt digest mismatch")
    doc = json.loads(receipt)
    if (not isinstance(doc, dict) or doc.get("kind") != "prior-package-signature"
            or doc.get("version") != 1 or doc.get("signature_verified") is not True
            or doc.get("trust") != "explicit-pinned-key"
            or doc.get("rollback_verified") is not False
            or doc.get("authorization_to_execute") is not False
            or doc.get("recovery_receipt_sha256") != expected_recovery
            or doc.get("recovery") != recovery_directory.name
            or not isinstance(doc.get("signer_fingerprint"), str)
            or not FINGERPRINT.fullmatch(doc["signer_fingerprint"])):
        raise ValueError("Invalid signature evidence receipt")
    recovery, raw = prior_input(recovery_directory, expected_recovery, doc["recovery"])
    if (doc.get("plan_sha256") != recovery["plan_sha256"]
            or doc.get("package_sha256") != digest(raw)
            or doc.get("package_name") != recovery["prior_package"]["name"]
            or doc.get("package_version") != recovery["prior_package"]["version"]):
        raise PermissionError("Signature evidence differs from recovery package")
    validate_trust(_read(directory, "public.key", MAX_KEY), doc["public_key_sha256"],
                   doc["approved_primary_fingerprint"],
                   _read(directory, "package.sig", MAX_SIGNATURE), doc["signature_sha256"])
    return doc


def attest_prior(root, guardian, recovery_name, expected_recovery, target_name, *,
                 signature, signature_sha, public_key, key_sha, fingerprint, confirm):
    if (not all(isinstance(n, str) and NAME.fullmatch(n) for n in (recovery_name, target_name))
            or not isinstance(expected_recovery, str) or not SHA.fullmatch(expected_recovery)):
        raise ValueError("Invalid recovery signature identity")
    validate_trust(public_key, key_sha, fingerprint, signature, signature_sha)
    root = Path(root)
    records = root / "developer-app-recovery"
    attestations = root / "developer-app-signatures"
    original, target = records / recovery_name, attestations / target_name
    with managed_operation(root, guardian, approval_action=ACTION) as check, workspace_lock(records):
        recovery, raw = prior_input(original, expected_recovery, recovery_name)
        package_sha = digest(raw)
        scope = (f"apps-recovery-signature:{recovery_name}:{expected_recovery}:{package_sha}:"
                 f"{signature_sha}:{key_sha}:{fingerprint}:{target_name}")
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit recovery signature confirmation required")
        check()
        if prior_input(original, expected_recovery, recovery_name) != (recovery, raw):
            raise PermissionError("Recovery package changed")
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        epoch = guardian.epoch
        attestations.mkdir(mode=0o700, exist_ok=True)
        _canonical(attestations, True)
        _sync_directory(root)
        with workspace_lock(attestations):
            if os.path.lexists(target):
                raise FileExistsError("Signature evidence destination already exists")
            manager, state = root.parents[3], root.parents[1]
            _canonical(manager, True)
            with tempfile.TemporaryDirectory(prefix=".developer-recovery-signature-", dir=manager) as temp:
                temporary = Path(temp)
                package, keys, trust, stage = (temporary / n for n in ("package", "keys", "trust", "record"))
                for directory in (package, keys, trust, stage):
                    directory.mkdir(mode=0o700)
                _write(package, "prior-package", raw)
                _write(package, "prior-package.sig", signature)
                _write(keys, "public.key", public_key)
                _write(keys, "ownertrust", (fingerprint + ":6:\n").encode("ascii"))
                deadline = time.monotonic() + 60

                def execute(command):
                    check()
                    result = _execute_command(command, temporary, check, deadline, artifact=False)
                    check()
                    if result["exit_code"]:
                        raise ValueError(f"Recovery signature refused (exit={result['exit_code']}, "
                                         f"output={result['log'][:1024]!r})")
                    return result["log"]

                signer = verify_pinned_signature(package, keys, trust, "prior-package", fingerprint, execute)
                if (_read(package, "prior-package", MAX_ARTIFACT) != raw
                        or _read(package, "prior-package.sig", MAX_SIGNATURE) != signature
                        or _read(keys, "public.key", MAX_KEY) != public_key
                        or prior_input(original, expected_recovery, recovery_name) != (recovery, raw)):
                    raise PermissionError("Recovery signature inputs changed")
                doc = {"version": 1, "kind": "prior-package-signature", "name": target_name,
                       "recovery": recovery_name, "recovery_receipt_sha256": expected_recovery,
                       "plan_sha256": recovery["plan_sha256"], "package_sha256": package_sha,
                       "package_name": recovery["prior_package"]["name"],
                       "package_version": recovery["prior_package"]["version"],
                       "signature_sha256": signature_sha, "public_key_sha256": key_sha,
                       "approved_primary_fingerprint": fingerprint, "signer_fingerprint": signer,
                       "trust": "explicit-pinned-key", "signature_verified": True,
                       "rollback_verified": False, "authorization_to_execute": False}
                _write(stage, "public.key", public_key)
                _write(stage, "package.sig", signature)
                receipt = encoded(doc)
                receipt_sha = digest(receipt)
                _write(stage, "receipt.json", receipt)
                verify_attestation(stage, receipt_sha, original, expected_recovery)
                inventory(state, prepared=(stage, target.relative_to(state).as_posix()))
                with guardian.authorized_publication(epoch, ("developer.execute",)):
                    check()
                    if os.path.lexists(target):
                        raise FileExistsError("Signature evidence destination already exists")
                    os.rename(stage, target)
                    _sync_directory(attestations)
                check()
                return {**doc, "receipt_sha256": receipt_sha}
