"""Human-only fixed build and private application lifecycle controller.

No host installation, shell, arbitrary executable or program arguments.
Run only from a reviewed managed installation.
"""
import argparse
import json
import os
import sys

from nexus import developer_build, developer_native_build, developer_arch_package
from nexus import developer_install, developer_run
from nexus.developer_apps_controller import name_argument, sha_argument
from nexus.developer_workspace import OID
from nexus.developer_task_controller import open_managed_controller

ACTIONS = {
    "build-python": developer_build.ACTION,
    "build-native": developer_native_build.ACTION,
    "package-arch": developer_arch_package.ACTION,
    "install-private": developer_install.INSTALL_ACTION,
    "run-private": developer_run.ACTION,
    "retire-private": developer_install.REMOVE_ACTION,
}


def commit_argument(value):
    if not OID.fullmatch(value):
        raise argparse.ArgumentTypeError("Expected lowercase commit SHA")
    return value


def confirm(scope):
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    print("NEXUS Developer — operação privada, sem rede.")
    print("Escopo: " + json.dumps(scope, ensure_ascii=True))
    print("A operação pode criar artefatos, registrar ou retirar um aplicativo privado,")
    print("ou executar código aprovado uma vez no sandbox. Não modifica pacotes do sistema.")
    return input("Digite YES para autorizar esta operação: ") == "YES"


def dispatch(root, guardian, args, *, confirm):
    operation = args.operation
    if operation not in ACTIONS:
        raise ValueError("Unsupported private lifecycle operation")
    if operation in {"build-python", "build-native"}:
        build = (developer_build.build_python if operation == "build-python"
                 else developer_native_build.build_native)
        return build(root, guardian, args.workspace, args.head, args.source,
                     args.source_receipt, args.build, confirm=confirm)
    if operation == "package-arch":
        return developer_arch_package.create_package(root, guardian, args.build,
                    args.manifest, args.target, confirm=confirm)
    if operation == "install-private":
        return developer_install.install_native(root, guardian, args.build,
                    args.manifest, args.target, confirm=confirm)
    if operation == "run-private":
        return developer_run.run_native(root, guardian, args.target,
                    args.receipt, confirm=confirm)
    if operation == "retire-private":
        return developer_install.uninstall_native(root, guardian, args.target,
                    args.receipt, confirm=confirm)
    raise ValueError("Unsupported private lifecycle operation")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in ACTIONS:
        sub = commands.add_parser(operation, allow_abbrev=False)
        if operation in {"build-python", "build-native"}:
            sub.add_argument("workspace", type=name_argument)
            sub.add_argument("head", type=commit_argument)
            sub.add_argument("source", type=name_argument)
            sub.add_argument("source_receipt", type=sha_argument)
            sub.add_argument("build", type=name_argument)
        elif operation in {"package-arch", "install-private"}:
            sub.add_argument("build", type=name_argument)
            sub.add_argument("manifest", type=sha_argument)
            sub.add_argument("target", type=name_argument)
        else:
            sub.add_argument("target", type=name_argument)
            sub.add_argument("receipt", type=sha_argument)
    args = parser.parse_args(argv)
    try:
        root, guardian = open_managed_controller({ACTIONS[args.operation]})
        result = dispatch(root, guardian, args, confirm=confirm)
        if not isinstance(result, dict):
            raise ValueError("Invalid lifecycle result")
        if result.get("authorization_to_execute", False) is not False:
            raise PermissionError("Unexpected system transaction authority")
        if args.operation == "run-private":
            if (type(result.get("exit_code")) is not int
                    or result.get("activation") != "not-authorized"
                    or result.get("state") != ("completed" if result["exit_code"] == 0 else "failed")):
                raise ValueError("Invalid execution result")
            status = 0 if result["exit_code"] == 0 else 1
        else:
            status = 0
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return status
    except (ValueError, OSError, RuntimeError, EOFError, KeyError, TypeError) as error:
        print(json.dumps({"state": "operation-unconfirmed", "error": str(error)[:1024],
                          "authorization_to_execute": False}, ensure_ascii=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
