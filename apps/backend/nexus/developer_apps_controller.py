"""Human-only app diagnostics controller; no system mutation entry point.

Use only from a reviewed managed installation. No sudo, shell, arbitrary
argv, API endpoint, or model-issued approvals are provided.
"""
import argparse
import json
import os
import sys

from nexus import developer_apps, developer_app_plan, developer_storage, developer_restore_drill
from nexus.developer_task_controller import open_managed_controller

DIAGNOSTICS = {
    "inventory": developer_apps.ACTION,
    "preview-remove": developer_app_plan.ACTION,
    "storage": developer_storage.ACTION,
    "restore-drill": developer_restore_drill.ACTION,
}
BLOCKED = ("system-install", "system-remove", "system-rollback")


def require_diagnostic(operation):
    if operation in BLOCKED:
        raise PermissionError(
            "System transaction disabled: independent full-system recovery "
            "and privileged controller are not homologated")
    if operation not in DIAGNOSTICS:
        raise ValueError("Unsupported app operation")
    return DIAGNOSTICS[operation]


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in (*DIAGNOSTICS, *BLOCKED):
        sub = commands.add_parser(operation)
        if operation == "preview-remove":
            sub.add_argument("target")
    args = parser.parse_args(argv)
    # Reject before opening managed data, issuing tokens or consulting evidence.
    try:
        action = require_diagnostic(args.operation)
        target = getattr(args, "target", None)
        if args.operation == "preview-remove":
            developer_app_plan.validate_request("remove", target, None)
        root, guardian = open_managed_controller({action})
        result = dispatch(root, guardian, args.operation, target, confirm=confirm)
        if not isinstance(result, dict):
            raise ValueError("Invalid diagnostic result")
        if result.get("authorization_to_execute", False) is not False:
            raise PermissionError("Unexpected system transaction authority")
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0
    except (ValueError, OSError, RuntimeError) as error:
        print(json.dumps({"state": "refused", "error": str(error)[:1024],
                          "authorization_to_execute": False}, ensure_ascii=True),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
