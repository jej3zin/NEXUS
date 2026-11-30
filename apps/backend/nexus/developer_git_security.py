"""Checks for exact Git identities across a human confirmation boundary."""
import re

SHA = re.compile(r"[0-9a-f]{40}")
BRANCH = re.compile(r"refs/heads/[A-Za-z0-9_-][A-Za-z0-9_./-]{0,200}")

# Explicit options override common repository settings that can hide changes.
REVIEW_DIFF = ("diff", "--no-ext-diff", "--no-textconv", "--no-color",
               "--no-relative", "--ignore-submodules=none", "--submodule=short",
               "--no-renames", "--full-index", "--binary", "--patch")


def checked_sha(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError("Invalid Git object identity")
    return value


def commit_snapshot(git):
    """Capture HEAD branch, current parent and exact stage-zero tree.

    Unborn branches are supported. An in-progress merge/rebase is intentionally
    not committed by this path: resolve and complete it in a separate review.
    """
    branch = git("symbolic-ref", "--quiet", "HEAD").strip()
    if not BRANCH.fullmatch(branch):
        raise ValueError("Named local branch required")
    git("check-ref-format", branch)
    # rev-parse --verify cannot distinguish unborn from other failures when
    # wrapped by the controller; show-ref --exists has version constraints.
    # for-each-ref returns no rows for an unborn branch.
    refs = git("for-each-ref", "--format=%(refname) %(objectname)", branch).splitlines()
    exact = [line.split(" ", 1)[1] for line in refs if line.startswith(branch + " ")]
    if len(exact) > 1:
        raise ValueError("Ambiguous branch")
    parent = checked_sha(exact[0]) if exact else "0"*40
    tree = checked_sha(git("write-tree", write=True).strip())
    return branch, parent, tree


def create_exact_commit(git, snapshot, message):
    """Create a commit from the approved tree, CAS the approved branch."""
    branch, parent, tree = snapshot
    if commit_snapshot(git) != snapshot:
        raise ValueError("Staged tree or branch changed after approval")
    args = ["commit-tree", tree]
    if parent != "0"*40:
        args.extend(("-p", parent))
    args.extend(("-m", message))
    candidate = checked_sha(git(*args, write=True).strip())
    if commit_snapshot(git) != snapshot:
        raise ValueError("Staged tree or branch changed before publication")
    git("update-ref", "--no-deref", "-m", "NEXUS approved commit", branch, candidate, parent, write=True)
    return candidate


def validate_merge(git, review):
    base = checked_sha(review["base_sha"])
    head = checked_sha(review["head_sha"])
    if git("rev-parse", "--verify", "HEAD^{commit}").strip() != base:
        raise ValueError("Base changed")
    if git("status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none").strip():
        raise ValueError("Workspace must be clean")
    if git("merge-base", base, head).strip() != base or base == head:
        raise ValueError("Only an exact fast-forward is supported")
    return head
