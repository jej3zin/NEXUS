"""Human-only app diagnostics controller; no system mutation entry point.

Use only from a reviewed managed installation. No sudo, shell, arbitrary
argv, API endpoint, or model-issued approvals are provided.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from nexus import developer_apps, developer_app_plan, developer_storage, developer_restore_drill
from nexus import developer_evidence_export
from nexus.developer_task_controller import open_managed_controller
from nexus import developer_app_signature, developer_app_recovery, developer_recovery_signature, developer_app_journal
from nexus.developer_patch import NAME, SHA, digest
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read

DIAGNOSTICS = {
    "inventory": developer_apps.ACTION,
    "preview-remove": developer_app_plan.ACTION,
    "storage": developer_storage.ACTION,
    "restore-drill": developer_restore_drill.ACTION,
}
EVIDENCE = {
    "preview-signed": developer_app_signature.ACTION,
    "prepare-recovery": developer_app_recovery.ACTION,
    "attest-prior": developer_recovery_signature.ACTION,
    "prepare-intent": developer_app_journal.PREPARE_ACTION,
    "observe-intent": developer_app_journal.OBSERVE_ACTION,
}
BLOCKED = ("system-install", "system-remove", "system-rollback")


def require_diagnostic(operation):
    if operation in BLOCKED:
        raise PermissionError(
            "System transaction disabled: independent full-system recovery "
            "and privileged controller are not homologated")
    actions = {**DIAGNOSTICS, **EVIDENCE}
    if operation not in actions:
        raise ValueError("Unsupported app operation")
    return actions[operation]


def confirm(scope):
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    print("NEXUS Developer — diagnóstico local, sem rede.")
    print("Escopo: " + json.dumps(scope, ensure_ascii=True))
    print("Não autoriza instalação, remoção ou restauração do sistema.")
    return input("Digite YES para autorizar esta operação: ") == "YES"


def dispatch(root, guardian, operation, target=None, *, confirm):
    require_diagnostic(operation)
    if operation == "preview-remove":
        developer_app_plan.validate_request("remove", target, None)
        return developer_app_plan.plan_apps(root, guardian, "remove", target, confirm=confirm)
    if target is not None:
        raise ValueError("Unexpected app diagnostic target")
    if operation == "inventory":
        return developer_apps.inventory_apps(root, guardian, confirm=confirm)
    if operation == "storage":
        return developer_storage.inspect_storage(root, guardian, confirm=confirm)
    if operation == "restore-drill":
        return developer_restore_drill.restore_drill(root, guardian, confirm=confirm)
    raise ValueError("Unsupported app operation")



def local_input(filename, maximum, expected=None):
    """Explicit terminal input only: canonical private file, bounded, no links."""
    path = Path(filename).expanduser()
    if not path.is_absolute():
        raise ValueError("Absolute private input path required")
    _canonical(path.parent, True)
    _canonical(path)
    raw = _read(path.parent, path.name, maximum)
    _canonical(path)
    if not raw or (expected is not None and digest(raw) != expected):
        raise PermissionError("Input file empty or digest mismatch")
    return raw


def sha_argument(value):
    if not SHA.fullmatch(value):
        raise argparse.ArgumentTypeError("Expected lowercase SHA-256")
    return value


def name_argument(value):
    if not NAME.fullmatch(value):
        raise argparse.ArgumentTypeError("Invalid record name")
    return value


def fingerprint_argument(value):
    if not developer_app_signature.FINGERPRINT.fullmatch(value):
        raise argparse.ArgumentTypeError("Expected uppercase primary fingerprint")
    return value


def add_trust_arguments(parser):
    parser.add_argument("--signature", required=True)
    parser.add_argument("--signature-sha", required=True, type=sha_argument)
    parser.add_argument("--public-key", required=True)
    parser.add_argument("--key-sha", required=True, type=sha_argument)
    parser.add_argument("--fingerprint", required=True, type=fingerprint_argument)


def evidence_arguments(parser, operation):
    if operation == "preview-signed":
        parser.add_argument("target")
        parser.add_argument("package_sha", type=sha_argument)
        add_trust_arguments(parser)
    elif operation == "prepare-recovery":
        parser.add_argument("name", type=name_argument)
        parser.add_argument("plan_file")
        parser.add_argument("plan_sha", type=sha_argument)
        parser.add_argument("--prior-filename")
        parser.add_argument("--prior-sha", type=sha_argument)
    elif operation == "attest-prior":
        parser.add_argument("recovery", type=name_argument)
        parser.add_argument("recovery_sha", type=sha_argument)
        parser.add_argument("name", type=name_argument)
        add_trust_arguments(parser)
    elif operation == "prepare-intent":
        parser.add_argument("name", type=name_argument)
        parser.add_argument("recovery", type=name_argument)
        parser.add_argument("recovery_sha", type=sha_argument)
        parser.add_argument("--attestation", type=name_argument)
        parser.add_argument("--attestation-sha", type=sha_argument)
    elif operation == "observe-intent":
        parser.add_argument("name", type=name_argument)
        parser.add_argument("intent_sha", type=sha_argument)


def trust_inputs(args):
    signature = local_input(args.signature, developer_app_signature.MAX_SIGNATURE, args.signature_sha)
    public_key = local_input(args.public_key, developer_app_signature.MAX_KEY, args.key_sha)
    developer_app_signature.validate_trust(public_key, args.key_sha, args.fingerprint,
                                          signature, args.signature_sha)
    return {"signature": signature, "signature_sha": args.signature_sha,
            "public_key": public_key, "key_sha": args.key_sha,
            "fingerprint": args.fingerprint}


def dispatch_evidence(root, guardian, args, *, confirm):
    """No transaction dispatch and no caller-supplied function or command."""
    operation = args.operation
    require_diagnostic(operation)
    if operation == "preview-signed":
        developer_app_plan.validate_request("install", args.target, args.package_sha)
        return developer_app_signature.plan_signed_install(
            root, guardian, args.target, args.package_sha, confirm=confirm, **trust_inputs(args))
    if operation == "prepare-recovery":
        if (args.prior_filename is None) != (args.prior_sha is None):
            raise ValueError("Complete prior package identity required")
        plan = json.loads(local_input(args.plan_file, developer_app_recovery.MAX_RECEIPT))
        developer_app_recovery.validate_plan(plan, args.plan_sha)
        return developer_app_recovery.prepare_recovery(
            root, guardian, args.name, plan, args.plan_sha, prior_filename=args.prior_filename,
            prior_sha=args.prior_sha, confirm=confirm)
    if operation == "attest-prior":
        return developer_recovery_signature.attest_prior(
            root, guardian, args.recovery, args.recovery_sha, args.name,
            confirm=confirm, **trust_inputs(args))
    if operation == "prepare-intent":
        if (args.attestation is None) != (args.attestation_sha is None):
            raise ValueError("Complete prior signature evidence identity required")
        return developer_app_journal.prepare_intent(
            root, guardian, args.name, args.recovery, args.recovery_sha,
            attestation_name=args.attestation, expected_attestation=args.attestation_sha, confirm=confirm)
    if operation == "observe-intent":
        return developer_app_journal.observe_intent(root, guardian, args.name, args.intent_sha,
                                                    confirm=confirm)
    raise ValueError("Unsupported evidence operation")



def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in (*DIAGNOSTICS, *EVIDENCE, *BLOCKED):
        sub = commands.add_parser(operation, allow_abbrev=False)
        if operation not in BLOCKED:
            sub.add_argument("--export", type=name_argument, metavar="NAME",
                             help="Export exact JSON to a private managed file after separate confirmation")
        if operation == "preview-remove":
            sub.add_argument("target")
        elif operation in EVIDENCE:
            evidence_arguments(sub, operation)
    args = parser.parse_args(argv)
    # Reject before opening managed data, issuing tokens or consulting evidence.
    try:
        action = require_diagnostic(args.operation)
        target = getattr(args, "target", None)
        if args.operation == "preview-remove":
            developer_app_plan.validate_request("remove", target, None)
        export_name = getattr(args, "export", None)
        actions = {action}
        if export_name is not None:
            actions.add(developer_evidence_export.ACTION)
        root, guardian = open_managed_controller(actions)
        if export_name is not None:
            developer_evidence_export.export_target(root, export_name)
        if args.operation in EVIDENCE:
            result = dispatch_evidence(root, guardian, args, confirm=confirm)
        else:
            result = dispatch(root, guardian, args.operation, target, confirm=confirm)
        if not isinstance(result, dict):
            raise ValueError("Invalid diagnostic result")
        if result.get("authorization_to_execute", False) is not False:
            raise PermissionError("Unexpected system transaction authority")
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        if export_name is not None:
            try:
                exported = developer_evidence_export.export_evidence(
                    root, guardian, export_name, result, confirm=confirm)
            except (ValueError, OSError, RuntimeError, EOFError, KeyError, TypeError) as error:
                print(json.dumps({"state": "operation-completed-export-unconfirmed",
                                  "error": str(error)[:1024], "authorization_to_execute": False},
                                 ensure_ascii=True), file=sys.stderr)
                return 1
            print(json.dumps({"state": "exported", **exported}, ensure_ascii=True), file=sys.stderr)
        return 0
    except (ValueError, OSError, RuntimeError, EOFError, KeyError, TypeError) as error:
        print(json.dumps({"state": "refused", "error": str(error)[:1024],
                          "authorization_to_execute": False}, ensure_ascii=True),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
