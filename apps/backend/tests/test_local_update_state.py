from contextlib import closing
import os
import sqlite3

import pytest

from nexus.local_update_policy import Candidate
from nexus.local_update_state import prepare_state, DATABASE
from nexus.local_update_release import selected
from nexus.schema import initialize_schema

C = Candidate("a" * 40, "b" * 40)
CONFIG = "nexus/foundation/Vault/note.md"


@pytest.fixture
def managed(tmp_path):
    root = tmp_path / "managed"
    root.mkdir(mode=0o700)
    for sha in (C.base_sha, C.head_sha):
        (root / "releases" / sha).mkdir(mode=0o700, parents=True)
    (root / "current").symlink_to("releases/" + C.base_sha)
    (root / "state").mkdir(mode=0o700)
    source = root / "state" / C.base_sha
    for path in (source, source / "nexus", source / "nexus/foundation"):
        path.mkdir(mode=0o700)
    initialize_schema(source / DATABASE)
    with closing(sqlite3.connect(source / DATABASE)) as db, db:
        db.execute("INSERT INTO memories VALUES ('fixture','original','test','time')")
    (source / DATABASE).chmod(0o600)
    note = source / CONFIG
    note.parent.mkdir(mode=0o700)
    note.write_text("private note")
    note.chmod(0o600)
    (source / "nexus/foundation/empty").mkdir(mode=0o700)
    token = source / "nexus/foundation/api-token"
    token.write_text("old-token")
    token.chmod(0o600)
    security = tmp_path / "security"
    security.mkdir(mode=0o700)
    (security / "guardian.db").write_bytes(b"stable security")
    return root, source, security


def test_prepares_independent_state_and_backup(managed):
    root, source, security = managed
    result = prepare_state(root, C, config_paths=(CONFIG,))
    target = result["state"]
    assert target == root / "state" / C.head_sha
    assert selected(root) == C.base_sha
    assert (target / CONFIG).read_text() == "private note"
    assert (target / "nexus/foundation/empty").is_dir()
    assert not (target / "nexus/foundation/api-token").exists()
    assert not (target / "nexus/security").exists()
    assert (security / "guardian.db").read_bytes() == b"stable security"
    with closing(sqlite3.connect(target / DATABASE)) as db, db:
        assert db.execute("SELECT content FROM memories").fetchone() == ("original",)
        db.execute("UPDATE memories SET content='candidate'")
    with closing(sqlite3.connect(source / DATABASE)) as db:
        assert db.execute("SELECT content FROM memories").fetchone() == ("original",)
    assert (root / "backups" / result["backup"] / "database.sqlite").is_file()
    with pytest.raises(FileExistsError):
        prepare_state(root, C, config_paths=(CONFIG,))


def test_empty_configuration_is_explicit_and_supported(managed):
    root, source, _ = managed
    (source / CONFIG).unlink()
    result = prepare_state(root, C, config_paths=())
    assert (result["state"] / DATABASE).is_file()
    assert (result["state"] / "nexus/foundation/Vault").is_dir()


def test_unknown_file_blocks_without_backup_or_state(managed):
    root, source, _ = managed
    with pytest.raises(ValueError, match="explicit review"):
        prepare_state(root, C, config_paths=())
    assert not (root / "backups").exists()
    assert not (root / "state" / C.head_sha).exists()


def test_security_inside_state_blocks(managed):
    root, source, _ = managed
    (source / "nexus/security").mkdir(mode=0o700)
    with pytest.raises(PermissionError, match="Security state"):
        prepare_state(root, C, config_paths=(CONFIG,))
    assert not (root / "backups").exists()


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "public"])
def test_unsafe_state_blocks(managed, kind):
    root, source, _ = managed
    path = source / CONFIG
    if kind == "symlink":
        path.unlink()
        path.symlink_to("/etc/passwd")
    elif kind == "hardlink":
        os.link(path, path.with_name("other"))
    else:
        path.chmod(0o666)
    with pytest.raises(PermissionError):
        prepare_state(root, C, config_paths=(CONFIG,))
    assert not (root / "state" / C.head_sha).exists()


def test_bootstrap_import_preserves_source_and_does_not_select(managed, tmp_path):
    from nexus.local_update_state import bootstrap_state
    import shutil
    root, source, security = managed
    (root / "current").unlink()
    independent = tmp_path / "reviewed-source"
    shutil.copytree(source, independent)
    result = bootstrap_state(root, independent, C.head_sha, config_paths=(CONFIG,))
    assert not (root / "current").exists()
    assert result["state"] == root / "state" / C.head_sha
    assert (independent / CONFIG).read_text() == "private note"
    assert (result["state"] / CONFIG).read_text() == "private note"
    assert not (result["state"] / "nexus/foundation/api-token").exists()
    assert (security / "guardian.db").read_bytes() == b"stable security"
    with pytest.raises(FileExistsError):
        bootstrap_state(root, independent, C.head_sha, config_paths=(CONFIG,))


def test_bootstrap_refuses_existing_selection(managed, tmp_path):
    from nexus.local_update_state import bootstrap_state
    import shutil
    root, source, _ = managed
    independent = tmp_path / "reviewed-source"
    shutil.copytree(source, independent)
    with pytest.raises(FileExistsError, match="already initialized"):
        bootstrap_state(root, independent, C.head_sha, config_paths=(CONFIG,))
    assert selected(root) == C.base_sha


def test_runtime_leases_are_not_copied(managed):
    root, source, _ = managed
    foundation = source / "nexus/foundation"
    for name in (".backend.lock", ".operational-history.lock", ".developer-startup.lock", "nexus.db.project-activity"):
        (foundation / name).touch(mode=0o600)
    result = prepare_state(root, C, config_paths=(CONFIG,))
    for name in (".backend.lock", ".operational-history.lock", ".developer-startup.lock", "nexus.db.project-activity"):
        assert (foundation / name).is_file()
        assert not (result["state"] / "nexus/foundation" / name).exists()


def test_unsafe_runtime_lease_still_rejected(managed):
    root, source, _ = managed
    (source / "nexus/foundation/.backend.lock").symlink_to("/dev/null")
    with pytest.raises(PermissionError):
        prepare_state(root, C, config_paths=(CONFIG,))


def test_prepare_refuses_live_backend_before_backup(managed):
    from nexus.local_credentials import backend_credential
    root, source, _ = managed
    foundation = source / "nexus/foundation"
    token = foundation / "api-token"
    token.write_text("a" * 64)
    with backend_credential(foundation, serving=True):
        with pytest.raises(RuntimeError, match="active writer"):
            prepare_state(root, C, config_paths=(CONFIG,))
        assert not (root / "backups").exists()
        assert not (root / "state" / C.head_sha).exists()
        assert selected(root) == C.base_sha
    result = prepare_state(root, C, config_paths=(CONFIG,))
    assert (result["state"] / DATABASE).is_file()
    assert token.read_text() == "a" * 64


def test_bootstrap_refuses_live_source(managed, tmp_path):
    from nexus.local_credentials import backend_credential
    from nexus.local_update_state import bootstrap_state
    import shutil
    root, source, _ = managed
    (root / "current").unlink()
    independent = tmp_path / "reviewed-source"
    shutil.copytree(source, independent)
    foundation = independent / "nexus/foundation"
    (foundation / "api-token").write_text("b" * 64)
    with backend_credential(foundation, serving=True):
        with pytest.raises(RuntimeError, match="active writer"):
            bootstrap_state(root, independent, C.head_sha, config_paths=(CONFIG,))
        assert not (root / "backups").exists()
        assert not (root / "state" / C.head_sha).exists()
        assert not (root / "current").exists()
    assert (bootstrap_state(root, independent, C.head_sha,
                            config_paths=(CONFIG,))["state"] / DATABASE).is_file()


def test_snapshot_holds_exclusive_directory_lease(managed, monkeypatch):
    import fcntl
    import nexus.local_update_state as state
    root, source, _ = managed
    original = state.create_bundle

    def checked(*args, **kwargs):
        fd = os.open(source / "nexus/foundation", os.O_RDONLY | os.O_DIRECTORY)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        finally:
            os.close(fd)
        return original(*args, **kwargs)

    monkeypatch.setattr(state, "create_bundle", checked)
    assert (prepare_state(root, C, config_paths=(CONFIG,))["state"] / DATABASE).is_file()


def test_state_budget_rejects_oversized_file_before_backup(managed):
    from nexus.local_update_config import MAX_FILE
    root, source, _ = managed
    with (source / CONFIG).open("wb") as stream:
        stream.truncate(MAX_FILE + 1)
    with pytest.raises(ValueError, match="backup capacity"):
        prepare_state(root, C, config_paths=(CONFIG,))
    assert not (root / "backups").exists()
    assert not (root / "state" / C.head_sha).exists()


def test_state_budget_rejects_aggregate_capacity_before_backup(managed):
    from nexus.local_update_config import MAX_FILE
    root, source, _ = managed
    paths = [CONFIG]
    for index in range(5):
        relative = f"nexus/foundation/large-{index}"
        with (source / relative).open("xb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.truncate(MAX_FILE)
        paths.append(relative)
    with pytest.raises(ValueError, match="backup capacity"):
        prepare_state(root, C, config_paths=tuple(paths))
    assert not (root / "backups").exists()
    assert not (root / "state" / C.head_sha).exists()


def test_prospective_inventory_does_not_mutate_state(managed, tmp_path):
    from nexus.local_update_state import inventory
    root, source, _ = managed
    stage = tmp_path / "draft"
    stage.mkdir(mode=0o700)
    (stage / "file").touch(mode=0o600)
    before = inventory(source)
    relative = "nexus/foundation/new"
    files, directories = inventory(source, prepared=(stage, relative))
    assert files == before[0] | {relative + "/file"}
    assert directories == before[1] | {relative}
    assert inventory(source) == before
    assert not (source / relative).exists()
    with pytest.raises(ValueError, match="Unsafe prospective"):
        inventory(source, prepared=(stage, "nexus/foundation/empty"))


def test_active_project_execution_blocks_snapshot(managed):
    from nexus.project_activity import project_activity
    root, source, _ = managed
    with project_activity(source / DATABASE) as acquired:
        assert acquired
        with pytest.raises(RuntimeError, match="active project execution"):
            prepare_state(root, C, config_paths=(CONFIG,))
        assert not (root / "backups").exists()
        assert not (root / "state" / C.head_sha).exists()
        assert selected(root) == C.base_sha
    result = prepare_state(root, C, config_paths=(CONFIG,))
    assert not (result["state"] / (DATABASE + ".project-activity")).exists()
    assert (source / (DATABASE + ".project-activity")).is_file()


def test_snapshot_holds_existing_project_execution_lease(managed, monkeypatch):
    import nexus.local_update_state as state
    from nexus.project_activity import project_activity
    root, source, _ = managed
    with project_activity(source / DATABASE) as acquired:
        assert acquired
    original = state.create_bundle
    def checked(*args, **kwargs):
        with project_activity(source / DATABASE) as acquired:
            assert not acquired
        return original(*args, **kwargs)
    monkeypatch.setattr(state, "create_bundle", checked)
    assert prepare_state(root, C, config_paths=(CONFIG,))["state"].is_dir()
    with project_activity(source / DATABASE) as acquired:
        assert acquired


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "public", "directory", "fifo"])
def test_unsafe_project_activity_lease_blocks_snapshot(managed, kind):
    root, source, _ = managed
    path = source / (DATABASE + ".project-activity")
    if kind == "symlink":
        path.symlink_to("/dev/null")
    elif kind == "hardlink":
        path.touch(mode=0o600)
        os.link(path, path.with_name("other"))
    elif kind == "public":
        path.touch(mode=0o600)
        path.chmod(0o644)
    elif kind == "directory":
        path.mkdir(mode=0o700)
    else:
        os.mkfifo(path, 0o600)
    with pytest.raises(PermissionError):
        prepare_state(root, C, config_paths=(CONFIG,))
    assert not (root / "backups").exists()


def test_absent_project_activity_lease_not_created_by_snapshot(managed):
    root, source, _ = managed
    relative = DATABASE + ".project-activity"
    assert not (source / relative).exists()
    result = prepare_state(root, C, config_paths=(CONFIG,))
    assert not (source / relative).exists()
    assert not (result["state"] / relative).exists()
