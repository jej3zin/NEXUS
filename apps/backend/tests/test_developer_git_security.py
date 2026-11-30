import subprocess
import pytest
from nexus.developer_git_security import commit_snapshot, create_exact_commit, validate_merge, REVIEW_DIFF


@pytest.fixture
def git_repo(tmp_path):
    def git(*args, write=False):
        result = subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=Fixture",
                                 "-c", "user.email=fixture@example.invalid", *args],
                                capture_output=True, text=True, check=True)
        return result.stdout
    git("init", "-b", "main")
    (tmp_path / "file.txt").write_text("initial\n")
    git("add", "file.txt")
    return tmp_path, git


def test_exact_commit_initial_and_next(git_repo):
    path, git = git_repo
    first = commit_snapshot(git)
    assert first[1] == "0"*40
    a = create_exact_commit(git, first, "initial")
    assert git("rev-parse", "HEAD").strip() == a
    (path / "file.txt").write_text("second\n")
    git("add", "file.txt")
    second = commit_snapshot(git)
    assert second[1] == a
    b = create_exact_commit(git, second, "second")
    assert git("rev-parse", "HEAD^{tree}").strip() == second[2]
    assert git("rev-parse", "HEAD^").strip() == a
    assert git("rev-parse", "HEAD").strip() == b
    assert not git("status", "--porcelain")


def test_changed_index_denied(git_repo):
    path, git = git_repo
    snapshot = commit_snapshot(git)
    (path / "file.txt").write_text("changed\n")
    git("add", "file.txt")
    with pytest.raises(ValueError, match="changed"):
        create_exact_commit(git, snapshot, "stale")


def test_changed_branch_denied(git_repo):
    _, git = git_repo
    snapshot = commit_snapshot(git)
    git("symbolic-ref", "HEAD", "refs/heads/other")
    with pytest.raises(ValueError, match="changed"):
        create_exact_commit(git, snapshot, "stale")


def test_merge_recheck_rejects_dirty_and_divergence(git_repo):
    path, git = git_repo
    a = create_exact_commit(git, commit_snapshot(git), "initial")
    git("switch", "-c", "feature")
    (path / "file.txt").write_text("next\n")
    git("add", "file.txt")
    b = create_exact_commit(git, commit_snapshot(git), "feature")
    git("switch", "main")
    review = {"base_sha":a, "head_sha":b}
    assert validate_merge(git, review) == b
    (path / "untracked").write_text("keep")
    with pytest.raises(ValueError, match="clean"):
        validate_merge(git, review)


def test_review_diff_explicit_options():
    assert "--no-relative" in REVIEW_DIFF
    assert "--ignore-submodules=none" in REVIEW_DIFF
    assert "--no-ext-diff" in REVIEW_DIFF
    assert "--no-textconv" in REVIEW_DIFF
