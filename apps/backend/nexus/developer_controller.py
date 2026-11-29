"""Human-operated local controller. Never register this module as an agent tool."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import sys
import hashlib
import tempfile
from contextlib import contextmanager

from nexus.developer import DeveloperStore
from nexus.developer_sandbox import run_isolated
from nexus.guardian import RuntimeGuardian, Policy

NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")
SHA = re.compile(r"[0-9a-f]{40}")

@contextmanager
def workspace_lock(root):
    fd = os.open(root / ".controller-lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)

def confirm(message):
    if not sys.stdin.isatty() or input(message + " [type YES]: ") != "YES":
        raise PermissionError("Human terminal confirmation required")

def git(workspace, root, guardian, *args, write=False, output_dir=None):
    argv = ["/usr/bin/git", "--no-pager", "-c", "core.hooksPath=/dev/null",
            "-c", "protocol.allow=never", "-c", "commit.gpgSign=false",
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
    parser.add_argument("action", choices=["init", "branch", "commit", "review", "merge", "release", "backup", "restore"])
    parser.add_argument("value", nargs="?", default="")
    args = parser.parse_args()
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
        approval_required=frozenset({"developer.git.write", "developer.review.approve"})))
    store = DeveloperStore(db)
    def approved(action, scope):
        confirm(scope)
        token = guardian.approve(action, scope)
        guardian.require(action, scope=scope, approval=token)
    with workspace_lock(root):
        guardian.require("developer.execute")
        if args.action == "backup":
            print(store.export())
            return
        if args.action == "restore":
            approved("developer.git.write", "Restore records into empty profile")
            with open(args.value, encoding="utf-8") as handle:
                print("Restored records:", store.restore(handle.read(8388609)))
            return
        if args.action == "init":
            approved("developer.git.write", "Initialize " + args.workspace)
            workspace.mkdir(mode=0o700, exist_ok=False)
            print(git(workspace, root, guardian, "init", "--initial-branch=main", write=True))
            return
        if workspace.is_symlink() or not workspace.is_dir() or not (workspace / ".git").is_dir() or (workspace / ".git").is_symlink():
            raise ValueError("Managed Git workspace required")
        if args.action == "branch":
            if not NAME.fullmatch(args.value) or args.value.startswith("-"):
                raise ValueError("Invalid branch")
            approved("developer.git.write", "Create branch " + args.value + " in " + args.workspace)
            print(git(workspace, root, guardian, "switch", "-c", args.value, write=True))
        elif args.action == "commit":
            if not args.value.strip() or len(args.value)>200:
                raise ValueError("Commit message required")
            print(git(workspace, root, guardian, "status", "--short"))
            print(git(workspace, root, guardian, "diff", "--no-ext-diff", "--no-textconv"))
            print(git(workspace, root, guardian, "diff", "--cached", "--no-ext-diff", "--no-textconv"))
            approved("developer.git.write", "Commit staged files in " + args.workspace + ": " + args.value)
            print(git(workspace, root, guardian, "commit", "-m", args.value, write=True))
        elif args.action == "review":
            if not NAME.fullmatch(args.value) or args.value.startswith("-"):
                raise ValueError("Base branch required")
            base = revision(workspace, root, guardian, "refs/heads/" + args.value)
            head = revision(workspace, root, guardian, "HEAD")
            print(git(workspace, root, guardian, "diff", "--no-ext-diff", "--no-textconv", base, head))
            key = store.create("review", "Review " + args.workspace, "Base " + base + " / head " + head)
            store.bind_review(key, args.workspace, base, head)
            store.change(key, "open", "")
            approved("developer.review.approve", "Approve review " + key + " " + base + " -> " + head)
            store.change(key, "approve", "Human terminal approval", True)
            print("Approved review:", key)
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
            if review["workspace"] != args.workspace or revision(workspace, root, guardian, "HEAD") != review["base_sha"]:
                raise ValueError("Review does not match current base")
            if git(workspace, root, guardian, "status", "--porcelain"):
                raise ValueError("Workspace must be clean")
            head = revision(workspace, root, guardian, review["head_sha"])
            approved("developer.git.write", "Fast-forward " + args.workspace + " to " + head)
            if revision(workspace, root, guardian, "HEAD") != review["base_sha"]:
                raise ValueError("Base changed after confirmation")
            print(git(workspace, root, guardian, "merge", "--ff-only", head, write=True))
            store.change(args.value, "comment", "Merged exact approved commit " + head)

if __name__ == "__main__":
    main()
