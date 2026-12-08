"""Human-only source and local Git operations, without remote or shell access."""
import argparse
import json
import os
from pathlib import Path
import sys
import tarfile

from nexus import developer_import, developer_patch, developer_conflicts, developer_workspace
from nexus.developer_access import managed_operation
from nexus.developer_apps_controller import local_input, name_argument, sha_argument
from nexus.developer_lifecycle_controller import commit_argument
from nexus.developer_task_controller import open_managed_controller
from nexus.guardian_storage import _canonical

PREVIEW_ACTION = "developer.source.conflicts.preview"
ACTIONS = {
    "import-source": developer_import.IMPORT_ACTION,
    "patch-source": developer_patch.ACTION,
    "preview-conflicts": PREVIEW_ACTION,
    "resolve-conflicts": developer_conflicts.ACTION,
    "create-workspace": developer_workspace.ACTION,
    "prepare-review": developer_workspace.REVIEW_ACTION,
    "merge-review": developer_workspace.MERGE_ACTION,
    "merge-divergent": developer_workspace.DIVERGENT_ACTION,
}
MAX_RESOLUTIONS = 2 * 1024**2


def confirm(scope):
    if os.getuid() == 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Normal-user interactive terminal required")
    print("NEXUS Developer — fontes e Git local, sem rede.")
    print("Escopo: " + json.dumps(scope, ensure_ascii=True))
    print("Pode ler fontes revisadas e criar novos rascunhos ou workspaces privados.")
    print("Não envia commits, executa código importado ou altera o checkout original.")
    return input("Digite YES para autorizar esta operação: ") == "YES"


def conflict_preview(root, guardian, names, receipts, *, confirm):
    names, receipts = tuple(names), tuple(receipts)
    if (len(names) != 3 or len(set(names)) != 3 or len(receipts) != 3
            or not all(isinstance(n, str) and developer_patch.NAME.fullmatch(n) for n in names)
            or not all(isinstance(s, str) and developer_patch.SHA.fullmatch(s) for s in receipts)):
        raise ValueError("Expected three distinct reviewed drafts")
    scope = "source-conflicts-preview:" + developer_conflicts.canonical_digest(
        {"names": names, "receipts": receipts})
    with managed_operation(root, guardian, approval_action=PREVIEW_ACTION) as check:
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit conflict preview confirmation required")
        check()
        token = guardian.approve(PREVIEW_ACTION, scope)
        guardian.require(PREVIEW_ACTION, scope=scope, approval=token)
        check()
        result = developer_conflicts.preview_conflicts(root, guardian, names, receipts)
        check()
        return result


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON resolution key")
        result[key] = value
    return result


def draft_result(result):
    if not isinstance(result, dict) or result.get("state") != "prepared" or result.get("executable") is not False:
        raise ValueError("Invalid source draft result")
    # Matches the exact receipt serialization used by the three source publishers.
    raw = (json.dumps(result, sort_keys=True) + "\n").encode()
    return {**result, "receipt_sha256": developer_patch.digest(raw)}


def dispatch(root, guardian, args, *, confirm):
    operation = args.operation
    if operation not in ACTIONS:
        raise ValueError("Unsupported source operation")
    if operation == "import-source":
        path = Path(args.archive).expanduser()
        if not path.is_absolute():
            raise ValueError("Absolute private archive path required")
        _canonical(path.parent, True)
        _canonical(path)
        return draft_result(developer_import.stage_import(root, guardian, args.name,
                            path, args.archive_sha, confirm=confirm))
    if operation == "patch-source":
        patch = local_input(args.patch_file, developer_patch.MAX_PATCH, args.patch_sha)
        return draft_result(developer_patch.stage_patch(root, guardian, args.source,
                            args.target, patch, args.source_receipt, args.patch_sha, confirm=confirm))
    if operation == "preview-conflicts":
        return conflict_preview(root, guardian, args.sources, args.receipts, confirm=confirm)
    if operation == "resolve-conflicts":
        raw = local_input(args.resolution_file, MAX_RESOLUTIONS, args.resolution_file_sha)
        choices = json.loads(raw, object_pairs_hook=unique_object)
        return draft_result(developer_conflicts.resolve_conflicts(root, guardian, args.sources,
                            args.receipts, args.target, args.preview_sha, choices, confirm=confirm))
    if operation == "create-workspace":
        return developer_workspace.promote_draft(root, guardian, args.source, args.target,
                                                  args.source_receipt, confirm=confirm)
    if operation == "prepare-review":
        return developer_workspace.prepare_review(root, guardian, args.origin, args.source,
                    args.target, args.branch, args.head, args.source_receipt, confirm=confirm)
    if operation == "merge-review":
        return developer_workspace.merge_review(root, guardian, args.review, args.source,
                    args.target, args.branch, args.base, args.head, args.source_receipt, confirm=confirm)
    if operation == "merge-divergent":
        return developer_workspace.merge_divergent(root, guardian, args.reviews, args.branches,
                    args.base, args.heads, args.sources, args.receipts, args.resolved,
                    args.resolved_sha, args.target, confirm=confirm)
    raise ValueError("Unsupported source operation")


def add_sources(parser):
    parser.add_argument("--sources", nargs=3, type=name_argument, required=True,
                        metavar=("BASE", "OURS", "THEIRS"))
    parser.add_argument("--receipts", nargs=3, type=sha_argument, required=True,
                        metavar=("BASE_SHA", "OURS_SHA", "THEIRS_SHA"))


def branch_argument(value):
    value = name_argument(value)
    if not value.startswith("review-"):
        raise argparse.ArgumentTypeError("Expected review- branch name")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in ACTIONS:
        sub = commands.add_parser(operation, allow_abbrev=False)
        if operation == "import-source":
            sub.add_argument("name", type=name_argument)
            sub.add_argument("archive")
            sub.add_argument("archive_sha", type=sha_argument)
        elif operation == "patch-source":
            sub.add_argument("source", type=name_argument)
            sub.add_argument("target", type=name_argument)
            sub.add_argument("source_receipt", type=sha_argument)
            sub.add_argument("patch_file")
            sub.add_argument("patch_sha", type=sha_argument)
        elif operation in {"preview-conflicts", "resolve-conflicts"}:
            add_sources(sub)
            if operation == "resolve-conflicts":
                sub.add_argument("target", type=name_argument)
                sub.add_argument("preview_sha", type=sha_argument)
                sub.add_argument("resolution_file")
                sub.add_argument("resolution_file_sha", type=sha_argument)
        elif operation == "create-workspace":
            sub.add_argument("source", type=name_argument)
            sub.add_argument("target", type=name_argument)
            sub.add_argument("source_receipt", type=sha_argument)
        elif operation in {"prepare-review", "merge-review"}:
            sub.add_argument("origin" if operation == "prepare-review" else "review", type=name_argument)
            sub.add_argument("source", type=name_argument)
            sub.add_argument("target", type=name_argument)
            sub.add_argument("branch", type=branch_argument)
            if operation == "merge-review":
                sub.add_argument("base", type=commit_argument)
            sub.add_argument("head", type=commit_argument)
            sub.add_argument("source_receipt", type=sha_argument)
        else:
            sub.add_argument("--reviews", nargs=2, type=name_argument, required=True)
            sub.add_argument("--branches", nargs=2, type=branch_argument, required=True)
            sub.add_argument("--base", type=commit_argument, required=True)
            sub.add_argument("--heads", nargs=2, type=commit_argument, required=True)
            add_sources(sub)
            sub.add_argument("resolved", type=name_argument)
            sub.add_argument("resolved_sha", type=sha_argument)
            sub.add_argument("target", type=name_argument)
    args = parser.parse_args(argv)
    try:
        root, guardian = open_managed_controller({ACTIONS[args.operation]})
        result = dispatch(root, guardian, args, confirm=confirm)
        if not isinstance(result, dict) or result.get("authorization_to_execute", False) is not False:
            raise ValueError("Invalid source operation result")
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0
    except (ValueError, OSError, RuntimeError, EOFError, KeyError, TypeError, tarfile.TarError) as error:
        print(json.dumps({"state": "operation-unconfirmed", "error": str(error)[:1024],
                          "authorization_to_execute": False}, ensure_ascii=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
