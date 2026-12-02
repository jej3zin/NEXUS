import subprocess

import pytest

from nexus.model_router_live_check import checked_head


def test_pinned_clean_worktree(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()

    git("init", "-q")
    path = tmp_path / "source.py"
    path.write_text("value = 1\n")
    git("add", "source.py")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "test")
    sha = git("rev-parse", "HEAD")
    assert checked_head(tmp_path, sha) == sha
    wrong = "0" * 40 if sha != "0" * 40 else "1" * 40
    with pytest.raises(RuntimeError, match="Expected clean pinned commit"):
        checked_head(tmp_path, wrong)
    (tmp_path / "local.log").write_text("test log")
    assert checked_head(tmp_path, sha) == sha
    path.write_text("value = 2\n")
    with pytest.raises(RuntimeError, match="Expected clean pinned commit"):
        checked_head(tmp_path, sha)
    git("add", "source.py")
    with pytest.raises(RuntimeError, match="Expected clean pinned commit"):
        checked_head(tmp_path, sha)
