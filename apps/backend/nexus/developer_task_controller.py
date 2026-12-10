"""Human terminal entry point for fixed Developer tasks on managed Foundation.

Run only from a reviewed trusted installation. No agent or HTTP exposure.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys

from nexus.developer_sandbox import ACTION, TASKS, run_task
from nexus.guardian import Policy
from nexus.guardian_storage import _canonical, open_guardian
from nexus.managed_guardian import managed_identity


def confirm(scope):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Interactive human terminal required")
    print("NEXUS Developer — tarefa isolada, sem rede e workspace somente leitura.")
    print("Escopo (tarefa:workspace:commit): " + scope)
    print("O código do projeto pode ser executado no sandbox. Não autoriza alterações ou instalação.")
    return input("Digite YES para autorizar esta operação: ") == "YES"


def open_managed_controller(actions):
    """Select the normal-user managed release; caller supplies fixed policy actions."""
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    return _open_managed_controller(actions)


def _open_managed_controller(actions):
    """Internal selection primitive; caller must authenticate its entry first."""
    if os.getuid() == 0:
        raise PermissionError("Normal-user managed controller required")
    if os.environ.get("NEXUS_SESSION_MODE") == "private":
        raise PermissionError("Private session cannot adopt managed Developer")
    os.umask(0o077)
    base = Path.home() / ".local/share/nexus"
    managed = base / "managed"
    _canonical(managed, True)
    pointer = managed / "current"
    if not pointer.is_symlink():
        raise PermissionError("No managed release selected")
    match = re.fullmatch(r"releases/([0-9a-f]{40})", os.readlink(pointer))
    if not match:
        raise PermissionError("Invalid managed release pointer")
    release = match.group(1)
    state = managed / "state" / release
    root = state / "nexus/foundation"
    security = base / "security"
    for key, expected in {
        "NEXUS_MANAGED_RELEASE": release,
        "NEXUS_GUARDIAN_ROOT": str(security),
    }.items():
        if key in os.environ and os.environ[key] != expected:
            raise PermissionError("Conflicting managed identity")
        os.environ[key] = expected
    if managed_identity(root) is None:
        raise PermissionError("Managed identity unavailable")
    guardian = open_guardian(security, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset(actions)))
    return root, guardian


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    parser.add_argument("task", choices=sorted(TASKS))
    parser.add_argument("head", help="Expected exact workspace commit SHA")
    args = parser.parse_args()
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error("Normal-user interactive terminal required")
    root, guardian = open_managed_controller({ACTION})
    result = run_task(root, guardian, args.workspace, args.task, args.head, confirm=confirm)
    # JSON escapes untrusted terminal output; never print raw control sequences.
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result.get("exit_code") == 0 and result.get("state", "passed") == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
