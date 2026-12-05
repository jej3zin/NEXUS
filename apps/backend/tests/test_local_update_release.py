import pytest
from nexus.local_update_release import selected, switch_release, rollback

A, B = "a" * 40, "b" * 40


@pytest.fixture
def root(tmp_path):
    for sha in (A, B):
        (tmp_path / "releases" / sha).mkdir(parents=True)
    (tmp_path / "current").symlink_to("releases/" + A)
    return tmp_path


def test_switch_and_rollback(root):
    switch_release(root, A, B)
    assert selected(root) == B
    rollback(root, B, A)
    assert selected(root) == A


def test_stale_base(root):
    with pytest.raises(ValueError):
        switch_release(root, B, A)
    assert selected(root) == A


def test_unstaged_release(root):
    with pytest.raises(ValueError):
        switch_release(root, A, "c" * 40)
    assert selected(root) == A


def test_noncanonical_selection_refused(root):
    (root / "current").unlink()
    (root / "current").symlink_to(root / "releases" / A)
    with pytest.raises(ValueError, match="Invalid current release"):
        selected(root)
