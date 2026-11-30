"""Human-operated local controller. Never register this module as an agent tool."""
import argparse
import asyncio
import os
from pathlib import Path
import re
import sys
import hashlib
import tempfile
import json
from nexus.developer_build import COMPILE_SCRIPT, build_manifest, verify_build
from nexus.developer_native_build import package_native, verify_native
from nexus.developer_multifile import source_set, compiler_argv, stage_sources
from nexus.developer_install import install_target, source_build, receipt_for, verify_installed, install_native, uninstall_native
from nexus.developer_arch_package import expected_package, package_target, verify_package, create_package
from nexus.developer_import import read_source_archive, unpack_source
from nexus.developer_patch import read_patch
from nexus.developer_bundle import read_bundle, validate_checkout_tree
from nexus.developer_conflicts import parse_merge_preview, review_resolution, resolution_input
from nexus.developer_git_security import REVIEW_DIFF, commit_snapshot, create_exact_commit, validate_merge
from nexus.developer_native_review import review_text
from nexus.developer_github import endpoint_for, fetch_record

from nexus.developer import DeveloperStore
from nexus.developer_sandbox import GIT_PREFIX, guardian_ticket, operation_scope, require_ticket, run_isolated, workspace_lock
from nexus.guardian import RuntimeGuardian, Policy

NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
SHA = re.compile(r"[0-9a-f]{40}")

def confirm(message):
    if not sys.stdin.isatty() or input(message + " [type YES]: ") != "YES":
        raise PermissionError("Human terminal confirmation required")

def git(workspace, root, guardian, *args, write=False, output_dir=None):
    argv = [*GIT_PREFIX, "-c", "commit.gpgSign=false",
            "-c", "user.name=NEXUS local", "-c", "user.email=nexus@localhost", *args]
    result = run_isolated(workspace, root, argv, guardian, True, write=write, output_dir=output_dir)
    if result["exit_code"]:
        raise RuntimeError("Git failed: " + result["log"])
    return result["log"].strip()

def revision(workspace, root, guardian, ref):
    value = git(workspace, root, guardian, "rev-parse", "--verify", ref + "^{commit}")
    if not SHA.fullmatch(value):
        raise ValueError("Invalid commit identity")
    return value

def main():
    parser = argparse.ArgumentParser(description="NEXUS trusted local development controller")
    parser.add_argument("workspace")
    parser.add_argument("action", choices=["init", "import-tar", "import-bundle", "stage-patch", "branch", "commit", "review", "conflict-preview", "review-resolution", "merge", "release", "build-python", "verify-build", "build-native", "verify-native", "install-native", "verify-installed", "uninstall-native", "package-arch", "verify-arch", "github-import", "backup", "restore"])
    parser.add_argument("value", nargs="?", default="")
    parser.add_argument("--branch", help="Explicit branch for import-bundle")
    args = parser.parse_args()
    if args.action != "import-bundle" and args.branch is not None:
        parser.error("--branch is only for import-bundle")
    if not NAME.fullmatch(args.workspace):
        parser.error("Invalid workspace")
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share") / "nexus" / "foundation"
    if not data.is_absolute() or data.is_symlink() or not data.is_dir() or data.stat().st_uid != os.getuid() or data.stat().st_mode & 0o077:
        raise PermissionError("Unsafe Foundation data directory")
    root = data / "workspaces"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise PermissionError("Unsafe workspace root")
    workspace = root / args.workspace
    db = data / "nexus.db"
    if not db.is_file() or db.is_symlink():
        raise ValueError("Initialize Foundation first")
    guardian = RuntimeGuardian(db, Policy(allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({"developer.git.write", "developer.review.approve", "developer.build", "developer.import", "developer.patch", "developer.install", "network.external", "developer.github.import"})))
    store = DeveloperStore(db)
    def approved(action, scope):
        ticket = guardian_ticket(guardian)
        confirm(scope)
        require_ticket(guardian, ticket)
        token = guardian.approve(action, scope)
        guardian.require(action, scope=scope, approval=token)
        require_ticket(guardian, ticket)
        return ticket
    with workspace_lock(root), operation_scope(guardian) as operation_ticket:
        require_ticket(guardian, operation_ticket)
        if args.action == "github-import":
            if os.environ.get("NEXUS_DEVELOPER_GITHUB") != "1":
                raise PermissionError("Optional GitHub adapter disabled")
            endpoint = endpoint_for(args.value)
            confirm("Allow one anonymous HTTPS GET to " + endpoint + "?")
            require_ticket(guardian, operation_ticket)
            record = asyncio.run(fetch_record(args.value, guardian,
                                              lambda: require_ticket(guardian, operation_ticket)))
            print(json.dumps(record, ensure_ascii=True, indent=2))
            ticket = approved("developer.github.import", "Import untrusted draft " +
                              record["source"] + " SHA256 " + record["sha256"])
            require_ticket(guardian, ticket)
            print(json.dumps(store.import_external_draft(record), indent=2))
            return
        if args.action == "backup":
            print(store.export())
            return
        if args.action == "restore":
            approved("developer.git.write", "Restore records into empty profile")
            with open(args.value, encoding="utf-8") as handle:
                backup = handle.read(8388609)
                require_ticket(guardian, operation_ticket)
                print("Restored records:", store.restore(backup))
            return
        if args.action == "init":
            approved("developer.git.write", "Initialize " + args.workspace)
            require_ticket(guardian, operation_ticket)
            workspace.mkdir(mode=0o700, exist_ok=False)
            print(git(workspace, root, guardian, "init", "--initial-branch=main", write=True))
            return
        if args.action == "import-tar":
            if os.path.lexists(workspace):
                raise ValueError("Workspace already exists")
            source = Path(args.value).expanduser()
            if not source.is_absolute():
                raise ValueError("Use an absolute path to an uncompressed source TAR")
            data_bytes, digest = read_source_archive(source)
            # Bind approval to the immutable bytes already read, not a mutable path.
            ticket = approved("developer.import", "Import source TAR SHA256 " + digest + " into " + args.workspace)
            def check():
                require_ticket(guardian, ticket)
            with tempfile.TemporaryDirectory(prefix=".import-", dir=root) as staging:
                target = Path(staging)
                evidence = unpack_source(data_bytes, target, check)
                check()
                git(target, root, guardian, "init", "--initial-branch=main", "--template=", write=True)
                check()
                if os.path.lexists(workspace):
                    raise ValueError("Workspace already exists")
                target.rename(workspace)
                print(json.dumps({"workspace": args.workspace, "archive_sha256": digest,
                                  **evidence, "state": "imported-uncommitted"}))
            return
        if args.action == "import-bundle":
            if os.path.lexists(workspace):
                raise ValueError("Workspace already exists")
            source = Path(args.value).expanduser()
            if not source.is_absolute() or not args.branch:
                raise ValueError("Use an absolute bundle path and explicit --branch")
            payload, digest, head = read_bundle(source, args.branch)
            ticket = approved("developer.import", "Import Git bundle SHA256 " + digest +
                              " branch " + args.branch + " at " + head + " into " + args.workspace)
            with tempfile.TemporaryDirectory(prefix=".bundle-", dir=root) as staging:
                target = Path(staging)
                require_ticket(guardian, ticket)
                git(target, root, guardian, "init", "--initial-branch=" + args.branch,
                    "--object-format=sha1", "--template=", write=True)
                bundle = target / ".git" / "nexus-import.bundle"
                with bundle.open("xb") as handle:
                    handle.write(payload)
                require_ticket(guardian, ticket)
                git(target, root, guardian, "bundle", "verify", ".git/nexus-import.bundle")
                # Unbundle writes objects only. Never clone source configuration or use a transport.
                git(target, root, guardian, "bundle", "unbundle", ".git/nexus-import.bundle", write=True)
                bundle.unlink()
                if revision(target, root, guardian, head) != head:
                    raise ValueError("Bundle branch commit mismatch")
                git(target, root, guardian, "fsck", "--strict", "--no-reflogs", head)
                tree = git(target, root, guardian, "ls-tree", "-r", "-l", "-z", head)
                evidence = validate_checkout_tree(tree)
                require_ticket(guardian, ticket)
                git(target, root, guardian, "update-ref", "refs/heads/" + args.branch, head, write=True)
                git(target, root, guardian, "read-tree", "--reset", "-u", head, write=True)
                if revision(target, root, guardian, "HEAD") != head:
                    raise ValueError("Imported HEAD mismatch")
                if git(target, root, guardian, "status", "--porcelain", "--untracked-files=all"):
                    raise ValueError("Imported checkout is not clean")
                require_ticket(guardian, ticket)
                if os.path.lexists(workspace):
                    raise ValueError("Workspace already exists")
                target.rename(workspace)
                print(json.dumps({"workspace": args.workspace, "bundle_sha256": digest,
                                  "branch": args.branch, "commit_sha": head, **evidence}))
            return
        if args.action in {"package-arch", "verify-arch"}:
            if not SHA.fullmatch(args.value):
                raise ValueError("Expected build commit SHA")
            receipt, filename, raw = expected_package(data, args.workspace, args.value)
            require_ticket(guardian, operation_ticket)
            if args.action == "package-arch":
                ticket = approved("developer.build", "Generate local Arch package " + filename +
                                  " binary SHA256 " + receipt["artifact"]["sha256"] +
                                  " manifest " + receipt["build_manifest_sha256"])
                result = create_package(data, args.workspace, args.value, receipt,
                                        lambda: require_ticket(guardian, ticket))
            else:
                result = verify_package(package_target(data, args.workspace, args.value),
                                        receipt, filename, raw)
                require_ticket(guardian, operation_ticket)
            print(json.dumps(result, indent=2))
            return
        if args.action in {"install-native", "verify-installed", "uninstall-native"}:
            if not SHA.fullmatch(args.value):
                raise ValueError("Expected build commit SHA")
            head = args.value
            if args.action == "install-native":
                _, manifest = source_build(data, args.workspace, head)
                receipt = receipt_for(args.workspace, head, manifest)
                ticket = approved("developer.install", "Install private native executable " + args.workspace +
                                  " " + head + " SHA256 " + receipt["artifact"]["sha256"] +
                                  " manifest " + receipt["build_manifest_sha256"])
                result = install_native(data, args.workspace, head, receipt,
                                        lambda: require_ticket(guardian, ticket))
            else:
                target = install_target(data, args.workspace, head)
                receipt = verify_installed(target, args.workspace, head)
                require_ticket(guardian, operation_ticket)
                result = receipt
                if args.action == "uninstall-native":
                    ticket = approved("developer.install", "Remove private native executable " + args.workspace +
                                      " " + head + " SHA256 " + receipt["artifact"]["sha256"])
                    result = uninstall_native(data, args.workspace, head, receipt,
                                              lambda: require_ticket(guardian, ticket))
            print(json.dumps(result, indent=2))
            return
        if args.action in {"verify-build", "verify-native"}:
            if not SHA.fullmatch(args.value):
                raise ValueError("Expected build commit SHA")
            exports = data / "developer-exports"
            kind = "-native-" if args.action == "verify-native" else "-python-"
            target = exports / (args.workspace + kind + args.value)
            if exports.is_symlink() or target.is_symlink() or not target.is_dir():
                raise ValueError("Build unavailable")
            fd = os.open(target / "manifest.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as handle:
                import stat
                if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                    raise ValueError("Invalid manifest file")
                raw = handle.read(16385)
            if len(raw) > 16384:
                raise ValueError("Manifest too large")
            manifest = json.loads(raw)
            if manifest.get("workspace") != args.workspace or manifest.get("commit_sha") != args.value:
                raise ValueError("Manifest identity mismatch")
            verify = verify_native if args.action == "verify-native" else verify_build
            print(json.dumps(verify(target, manifest), indent=2))
            return
        if workspace.is_symlink() or not workspace.is_dir() or not (workspace / ".git").is_dir() or (workspace / ".git").is_symlink():
            raise ValueError("Managed Git workspace required")
        if args.action == "stage-patch":
            patch_path = Path(args.value).expanduser()
            if not patch_path.is_absolute():
                raise ValueError("Use an absolute patch path")
            patch, digest, files = read_patch(patch_path)
            head = revision(workspace, root, guardian, "HEAD")
            ticket = guardian_ticket(guardian)

            def require_clean():
                require_ticket(guardian, ticket)
                if revision(workspace, root, guardian, "HEAD") != head:
                    raise ValueError("Base commit changed")
                if git(workspace, root, guardian, "status", "--porcelain", "--untracked-files=all"):
                    raise ValueError("Patch requires a clean index and working tree")
                # Refuse existing nonregular index entries for the affected paths.
                for path in files:
                    entry = git(workspace, root, guardian, "ls-files", "--stage", "--", path)
                    if entry and (not entry.startswith("100644 ") or "\n" in entry):
                        raise ValueError("Unsupported existing index mode")
                require_ticket(guardian, ticket)

            def apply(check_only):
                argv = [*GIT_PREFIX, "apply", "--cached", "--whitespace=error"]
                if check_only:
                    argv.append("--check")
                result = run_isolated(workspace, root, [*argv, "-"], guardian, True,
                                      write=not check_only, input_bytes=patch,
                                      operation_ticket=ticket)
                if result["exit_code"]:
                    raise RuntimeError("Patch check or staging failed; inspect index before retry")

            require_clean()
            apply(True)
            # Plain UTF-8 excludes terminal control characters; repr also escapes
            # invisible Unicode characters in the exact reviewed patch.
            print(repr(patch.decode("utf-8")))
            print("Files:", ", ".join(files))
            approved_ticket = approved("developer.patch", "Stage patch SHA256 " + digest +
                                       " at " + head + " in " + args.workspace)
            if approved_ticket != ticket:
                raise PermissionError("Guardian changed after patch preview")
            require_clean()
            apply(True)
            require_clean()
            apply(False)
            require_ticket(guardian, ticket)
            print(json.dumps({"workspace": args.workspace, "base_sha": head,
                              "patch_sha256": digest, "files": files, "state": "index-staged"}))
        elif args.action == "branch":
            if not NAME.fullmatch(args.value) or args.value.startswith("-"):
                raise ValueError("Invalid branch")
            approved("developer.git.write", "Create branch " + args.value + " in " + args.workspace)
            print(git(workspace, root, guardian, "switch", "-c", args.value, write=True))
        elif args.action == "commit":
            if not args.value.strip() or len(args.value)>200:
                raise ValueError("Commit message required")
            for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer"):
                if os.path.lexists(workspace / ".git" / marker):
                    raise ValueError("Complete the existing Git operation separately")
            def staged_git(*command, write=False):
                return git(workspace, root, guardian, *command, write=write)
            snapshot = commit_snapshot(staged_git)
            branch, parent, tree = snapshot
            # Compare immutable trees rather than the mutable index during preview.
            comparison = "4b825dc642cb6eb9a060e54bf8d69288fbee4904" if parent == "0"*40 else parent
            diff = staged_git(*REVIEW_DIFF, comparison, tree, "--")
            if not diff or len(diff.encode("utf-8")) > 128 * 1024 or "\ufffd" in diff:
                raise ValueError("Empty, oversized or undecodable staged diff")
            print(ascii(diff))
            approved("developer.git.write", "Commit " + args.workspace + " " + branch + " parent " +
                     parent + " tree " + tree + ": " + ascii(args.value))
            for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer"):
                if os.path.lexists(workspace / ".git" / marker):
                    raise ValueError("Git operation started after approval")
            print("Committed:", create_exact_commit(staged_git, snapshot, args.value))
        elif args.action == "conflict-preview":
            if not SHA.fullmatch(args.value):
                raise ValueError("Expected exact other commit SHA")
            base = revision(workspace, root, guardian, "HEAD")
            other = revision(workspace, root, guardian, args.value)
            if base == other:
                raise ValueError("Distinct commits required")
            ticket = approved("developer.git.write", "Preview merge tree for " + base + " and " + other +
                              " in " + args.workspace + " (writes temporary Git objects only)")
            result = run_isolated(workspace, root, [*GIT_PREFIX, "-c", "merge.renames=false",
                                  "merge-tree", "--write-tree", "--name-only", "-z", base, other],
                                  guardian, True, write=True, operation_ticket=ticket)
            require_ticket(guardian, ticket)
            if result["exit_code"] not in (0, 1):
                raise RuntimeError("Merge preview failed")
            tree, paths = parse_merge_preview(result["log"])
            if result["exit_code"] == 1 and not paths:
                raise ValueError("Unsupported conflict output; inspect locally")
            print(json.dumps({"base_sha": base, "other_sha": other, "tree_sha": tree,
                              "conflicts": paths, "state": "conflicts" if result["exit_code"] else "clean-preview"}))
        elif args.action == "review-resolution":
            refs = resolution_input(args.value)
            def read(*command):
                return git(workspace, root, guardian, *command)
            evidence = review_resolution(read, **refs)
            validate_checkout_tree(read("ls-tree", "-r", "-l", "-z", refs["candidate"]))
            # Show both parent comparisons, with terminal-safe escaping.
            for parent in (refs["base"], refs["other"]):
                print("Diff against", parent)
                diff = read(*REVIEW_DIFF, parent, refs["candidate"], "--")
                if diff:
                    print(review_text(args.workspace, parent, refs["candidate"], diff)[0])
                else:
                    print("No tree differences from this parent")
            key = store.create("review", "Conflict resolution " + args.workspace, json.dumps(evidence))
            store.bind_review(key, args.workspace, refs["base"], refs["candidate"])
            store.change(key, "open", "")
            approved("developer.review.approve", "Approve resolved review " + key + " " +
                     refs["base"] + " + " + refs["other"] + " -> " + refs["candidate"])
            require_ticket(guardian, operation_ticket)
            if review_resolution(read, **refs) != evidence:
                raise ValueError("Resolution changed")
            store.approve_bound_review(key, args.workspace, refs["base"], refs["candidate"],
                                       "Human approved exact two-parent resolution")
            print("Approved resolution:", key)
        elif args.action == "review":
            if not NAME.fullmatch(args.value) or args.value.startswith("-"):
                raise ValueError("Base branch required")
            base = revision(workspace, root, guardian, "refs/heads/" + args.value)
            head = revision(workspace, root, guardian, "HEAD")
            diff = git(workspace, root, guardian, *REVIEW_DIFF, base, head, "--")
            print(review_text(args.workspace, base, head, diff)[0])
            key = store.create("review", "Review " + args.workspace, "Base " + base + " / head " + head)
            store.bind_review(key, args.workspace, base, head)
            store.change(key, "open", "")
            approved("developer.review.approve", "Approve review " + key + " " + base + " -> " + head)
            require_ticket(guardian, operation_ticket)
            store.approve_bound_review(key, args.workspace, base, head, "Human terminal approval")
            print("Approved review:", key)
        elif args.action == "build-native":
            head = revision(workspace, root, guardian, "HEAD")
            if args.value != head:
                raise ValueError("Supply the exact current commit SHA")
            sources = source_set(git(workspace, root, guardian, "ls-tree", "-r", "-l", "-z", head))
            blob = next(entry["blob"] for entry in sources if entry["path"] == "main.c")
            source_digest = hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()
            ticket = approved("developer.build", "Compile native C source set at " + head +
                              " manifest " + source_digest + " in " + args.workspace)
            def read_blob(sha):
                result = run_isolated(workspace, root, [*GIT_PREFIX, "cat-file", "blob", sha],
                                      guardian, True, operation_ticket=ticket)
                if result["exit_code"]:
                    raise ValueError("Cannot read source blob")
                return result["log"]
            exports = data / "developer-exports"
            exports.mkdir(mode=0o700, exist_ok=True)
            if exports.is_symlink() or exports.stat().st_uid != os.getuid() or exports.stat().st_mode & 0o077:
                raise PermissionError("Unsafe export directory")
            target = exports / (args.workspace + "-native-" + head)
            if os.path.lexists(target):
                raise ValueError("Build already exists; verify existing artifact")
            # Private snapshot contains only verified committed C/H blobs.
            with tempfile.TemporaryDirectory(prefix=".native-input-", dir=root) as empty, \
                 tempfile.TemporaryDirectory(prefix=".native-output-", dir=exports) as staging:
                out = Path(staging)
                stage_sources(Path(empty), sources, read_blob, lambda: require_ticket(guardian, ticket))
                require_ticket(guardian, ticket)
                version = run_isolated(Path(empty), root, ["/usr/bin/cc", "--version"], guardian,
                                       True, operation_ticket=ticket)
                if version["exit_code"]:
                    raise RuntimeError("Native compiler unavailable")
                result = run_isolated(Path(empty), root, compiler_argv(sources), guardian, True,
                                      output_dir=out, operation_ticket=ticket)
                require_ticket(guardian, ticket)
                if result["exit_code"]:
                    raise RuntimeError("Native compilation failed: " + repr(result["log"][:4096]))
                manifest = package_native(out, args.workspace, head, blob, version["log"].splitlines()[0],
                                          result["log"], sources=sources)
                verify_native(out, manifest)
                require_ticket(guardian, ticket)
                if os.path.lexists(target):
                    raise ValueError("Build already exists")
                out.rename(target)
                print("Native build:", target)
        elif args.action == "build-python":
            head = revision(workspace, root, guardian, "HEAD")
            if args.value != head:
                raise ValueError("Supply the exact current commit SHA")
            ticket = approved("developer.build", "Compile Python bytecode from " + args.workspace + " at " + head)
            exports = data / "developer-exports"
            exports.mkdir(mode=0o700, exist_ok=True)
            if exports.is_symlink() or exports.stat().st_uid != os.getuid() or exports.stat().st_mode & 0o077:
                raise PermissionError("Unsafe export directory")
            target = exports / (args.workspace + "-python-" + head)
            if os.path.lexists(target):
                raise ValueError("Build already exists; verify existing artifact")
            with tempfile.TemporaryDirectory(prefix=".build-", dir=exports) as staging:
                out = Path(staging)
                require_ticket(guardian, ticket)
                git(workspace, root, guardian, "archive", "--format=tar", "--output=/out/source.tar", head, output_dir=out)
                require_ticket(guardian, ticket)
                result = run_isolated(workspace, root, ["/usr/bin/python", "-I", "-S", "-c", COMPILE_SCRIPT],
                                      guardian, True, output_dir=out)
                require_ticket(guardian, ticket)
                if result["exit_code"]:
                    raise RuntimeError("Python bytecode compilation failed")
                manifest = build_manifest(out, args.workspace, head, json.loads(result["log"]))
                (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                verify_build(out, manifest)
                require_ticket(guardian, ticket)
                # All files are complete before the directory is published.
                # Cooperating controllers share the workspace lock.
                if os.path.lexists(target):
                    raise ValueError("Build already exists")
                out.rename(target)
                print("Build:", target)
        elif args.action == "release":
            if not re.fullmatch(r"v[0-9]+(?:\.[0-9]+){1,3}", args.value):
                raise ValueError("Version tag required, e.g. v1.0.0")
            head = revision(workspace, root, guardian, "HEAD")
            approved("developer.git.write", "Package and tag " + head + " as " + args.value)
            exports = data / "developer-exports"
            exports.mkdir(mode=0o700, exist_ok=True)
            if exports.is_symlink() or exports.stat().st_uid != os.getuid() or exports.stat().st_mode & 0o077:
                raise PermissionError("Unsafe export directory")
            with tempfile.TemporaryDirectory(prefix=".release-", dir=exports) as staging:
                out = Path(staging)
                git(workspace, root, guardian, "archive", "--format=tar", "--output=/out/package.tar", head, output_dir=out)
                package = out / "package.tar"
                digest = hashlib.sha256(package.read_bytes()).hexdigest()
                target = exports / (args.workspace + "-" + args.value)
                target.mkdir(mode=0o700, exist_ok=False)
                try:
                    git(workspace, root, guardian, "tag", args.value, head, write=True)
                    package.rename(target / "package.tar")
                    (target / "SHA256SUMS").write_text(digest + "  package.tar\n", encoding="utf-8")
                    key = store.create("release", args.value, "Commit " + head + "\nSHA256 " + digest)
                    print("Release:", key, target)
                except BaseException:
                    print("Release interrupted; inspect local tag and artifacts before retry", file=sys.stderr)
                    raise
        elif args.action == "merge":
            review = store.approved_review(args.value)
            if review["workspace"] != args.workspace:
                raise ValueError("Review does not match workspace")
            def read(*command):
                return git(workspace, root, guardian, *command)
            head = validate_merge(read, review)
            approved("developer.git.write", "Fast-forward " + args.workspace + " from " + review["base_sha"] + " to " + head)
            if store.approved_review(args.value) != review or validate_merge(read, review) != head:
                raise ValueError("Approved merge changed")
            print(git(workspace, root, guardian, "merge", "--ff-only", head, write=True))
            store.change(args.value, "comment", "Merged exact approved commit " + head)

if __name__ == "__main__":
    main()
