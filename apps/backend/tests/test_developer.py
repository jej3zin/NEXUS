import pytest
from nexus.developer import DeveloperStore

def test_review_lifecycle(tmp_path):
    path = tmp_path / "developer.db"
    path.touch()
    store = DeveloperStore(path)
    key = store.create("review", "Review", "Local change")
    store.change(key, "open", "")
    with pytest.raises(ValueError):
        store.change(key, "approve", "", False)
    store.change(key, "request_changes", "Fix tests")
    store.change(key, "reopen", "")
    store.bind_review(key, "sample", "a"*40, "b"*40)
    store.change(key, "approve", "", True)
    reopened = DeveloperStore(path)
    assert reopened.list()[0]["state"] == "approved"
    assert len(reopened.history(key)) == 6
    assert reopened.approved_review(key)["head_sha"] == "b"*40
    with pytest.raises(ValueError):
        reopened.bind_review(key, "sample", "a"*40, "c"*40)


def test_restore_does_not_restore_approval(tmp_path):
    source = tmp_path / "source.db"
    target = tmp_path / "target.db"
    source.touch()
    target.touch()
    original = DeveloperStore(source)
    key = original.create("review", "Review", "Local change")
    original.bind_review(key, "sample", "a"*40, "b"*40)
    original.change(key, "open", "")
    original.change(key, "approve", "", True)
    restored = DeveloperStore(target)
    assert restored.restore(original.export()) == 1
    assert restored.list()[0]["state"] == "open"
    with pytest.raises(PermissionError):
        restored.approved_review(key)
    with pytest.raises(ValueError):
        restored.restore(original.export())


def test_sandbox_rejects_unapproved_or_outside_workspace(tmp_path):
    from nexus.developer_sandbox import run_task
    from nexus.guardian import Policy
    root = tmp_path / "workspaces"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    guardian = Policy(allowed=frozenset({"developer.execute"}))
    with pytest.raises(PermissionError):
        run_task(outside, root, "git-status", guardian, False)
    with pytest.raises(ValueError):
        run_task(outside, root, "git-status", guardian, True)
    with pytest.raises(ValueError):
        run_task(outside, root, "unknown", guardian, True)


def test_fixed_git_tasks_disable_repository_hooks_and_fsmonitor():
    from nexus.developer_sandbox import GIT_PREFIX, TASKS
    assert "--no-replace-objects" in GIT_PREFIX
    assert "core.hooksPath=/dev/null" in GIT_PREFIX
    assert "core.fsmonitor=false" in GIT_PREFIX
    assert "protocol.allow=never" in GIT_PREFIX
    for name, argv in TASKS.items():
        if name.startswith("git-"):
            assert tuple(argv[:len(GIT_PREFIX)]) == GIT_PREFIX
    assert "--no-ext-diff" in TASKS["git-diff"]
    assert "--no-textconv" in TASKS["git-diff"]


def test_controller_uses_hardened_git_prefix(monkeypatch, tmp_path):
    from nexus import developer_controller
    from nexus.developer_sandbox import GIT_PREFIX
    calls = []
    def fake_run(workspace, root, argv, guardian, confirmed, **kwargs):
        calls.append((argv, confirmed, kwargs))
        return {"exit_code": 0, "log": "ok"}
    monkeypatch.setattr(developer_controller, "run_isolated", fake_run)
    assert developer_controller.git(tmp_path, tmp_path, object(), "status") == "ok"
    argv, confirmed, kwargs = calls[0]
    assert tuple(argv[:len(GIT_PREFIX)]) == GIT_PREFIX
    assert confirmed is True
    assert kwargs["write"] is False


def test_workspace_lock_is_exclusive_and_released(tmp_path):
    from nexus.developer_sandbox import workspace_lock
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    with workspace_lock(root):
        with pytest.raises(RuntimeError, match="Another developer operation"):
            with workspace_lock(root):
                pytest.fail("Concurrent operation admitted")
    with workspace_lock(root):
        pass


def test_workspace_lock_rejects_symlink(tmp_path):
    from nexus.developer_sandbox import workspace_lock
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    target = tmp_path / "target"
    target.write_text("untouched")
    (root / ".controller-lock").symlink_to(target)
    with pytest.raises(OSError):
        with workspace_lock(root):
            pytest.fail("Symlink lock admitted")
    assert target.read_text() == "untouched"


def test_run_task_cannot_overlap_controller(monkeypatch, tmp_path):
    from nexus import developer_sandbox
    from nexus.guardian import Policy, RuntimeGuardian
    from nexus.schema import initialize_schema
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    workspace = root / "sample"
    workspace.mkdir()
    db = tmp_path / "foundation.db"
    initialize_schema(db)
    guardian = RuntimeGuardian(db, Policy(allowed=frozenset({"developer.execute"})))
    calls = []
    def fake_run(*args, **kwargs):
        calls.append(args)
        return {"exit_code": 0, "log": ""}
    monkeypatch.setattr(developer_sandbox, "run_isolated", fake_run)
    with developer_sandbox.workspace_lock(root):
        with pytest.raises(RuntimeError, match="Another developer operation"):
            developer_sandbox.run_task(workspace, root, "git-status", guardian, True)
    assert not calls
    assert developer_sandbox.run_task(workspace, root, "git-status", guardian, True)["exit_code"] == 0
    assert len(calls) == 1


def test_developer_guardian_ticket_detects_external_stop_resume(tmp_path):
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.developer_sandbox import guardian_ticket, require_ticket
    from nexus.schema import initialize_schema
    path = tmp_path / "guardian.db"
    initialize_schema(path)
    worker = RuntimeGuardian(path, Policy(allowed=frozenset({"developer.execute"})))
    control = RuntimeGuardian(path, Policy(allowed=frozenset({"guardian.stop", "guardian.resume"})))
    ticket = guardian_ticket(worker)
    require_ticket(worker, ticket)
    control.set_stopped(True)
    with pytest.raises(PermissionError):
        require_ticket(worker, ticket)
    control.set_stopped(False)
    assert worker.epoch == 0
    with pytest.raises(PermissionError, match="Guardian changed"):
        require_ticket(worker, ticket)
    require_ticket(worker, guardian_ticket(worker))


def test_developer_guardian_ticket_denies_marker(tmp_path):
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.developer_sandbox import guardian_ticket
    path = tmp_path / "guardian.db"
    worker = RuntimeGuardian(path, Policy(allowed=frozenset({"developer.execute"})))
    path.with_name(path.name + ".guardian-stop").touch()
    with pytest.raises(PermissionError):
        guardian_ticket(worker)


def test_developer_schema_migrates_v3_preserving_records(tmp_path):
    import sqlite3
    from nexus.schema import initialize_schema, check_schema, SCHEMA_VERSION
    path = tmp_path / "foundation.db"
    initialize_schema(path)
    store = DeveloperStore(path)
    key = store.create("issue", "Existing", "Preserve")
    with sqlite3.connect(path) as db:
        db.execute("UPDATE schema_version SET version=3")
    initialize_schema(path)
    check_schema(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT version FROM schema_version").fetchone() == (SCHEMA_VERSION,)
    assert DeveloperStore(path).list()[0]["id"] == key


def test_recorded_test_history_is_immutable(tmp_path):
    path = tmp_path / "developer.db"
    path.touch()
    store = DeveloperStore(path)
    key = store.begin_test_run("sample", "a"*40)
    assert store.runs()[0]["state"] == "running"
    store.finish_test_run(key, "failed", 12, 1, "failure")
    row = DeveloperStore(path).run_detail(key)
    import hashlib
    assert row["log_sha256"] == hashlib.sha256(b"failure").hexdigest()
    assert row["commit_sha"] == "a"*40
    assert "log" not in store.runs()[0]
    with pytest.raises(ValueError):
        store.finish_test_run(key, "passed", 1, 0, "")


def test_recorded_test_detects_changed_head(monkeypatch, tmp_path):
    from nexus import developer_sandbox as sandbox
    path = tmp_path / "developer.db"
    path.touch()
    store = DeveloperStore(path)
    monkeypatch.setattr(sandbox, "guardian_ticket", lambda guardian: (0, 0))
    monkeypatch.setattr(sandbox, "require_ticket", lambda guardian, ticket: None)
    heads = iter(["a"*40, "b"*40])
    def fake_run(workspace, root, argv, guardian, confirmed):
        log = next(heads) if "rev-parse" in argv else ""
        return {"exit_code": 0, "log": log}
    monkeypatch.setattr(sandbox, "run_isolated", fake_run)
    result = sandbox.recorded_test(tmp_path / "sample", tmp_path, object(), store)
    assert result["state"] == "source_changed"
    assert store.run_detail(result["run_id"])["log"] is None


def test_recorded_test_rejects_dirty_workspace(monkeypatch, tmp_path):
    from nexus import developer_sandbox as sandbox
    path = tmp_path / "developer.db"
    path.touch()
    store = DeveloperStore(path)
    monkeypatch.setattr(sandbox, "guardian_ticket", lambda guardian: (0, 0))
    monkeypatch.setattr(sandbox, "require_ticket", lambda guardian, ticket: None)
    monkeypatch.setattr(sandbox, "run_isolated", lambda *args: {"exit_code": 0, "log": "?? file"})
    with pytest.raises(ValueError, match="clean workspace"):
        sandbox.recorded_test(tmp_path / "sample", tmp_path, object(), store)
    assert store.runs() == []


def test_python_build_manifest_detects_tampering(tmp_path):
    from nexus.developer_build import build_manifest, verify_build
    (tmp_path / "source.tar").write_bytes(b"source")
    (tmp_path / "bytecode.zip").write_bytes(b"bytecode")
    manifest = build_manifest(tmp_path, "sample", "a"*40, {"python": "3.12.1", "magic": "01020304", "files": 1})
    assert verify_build(tmp_path, manifest) == manifest
    (tmp_path / "bytecode.zip").write_bytes(b"changed")
    with pytest.raises(ValueError, match="manifest mismatch"):
        verify_build(tmp_path, manifest)


def test_python_build_rejects_symlink_artifact(tmp_path):
    from nexus.developer_build import fingerprint
    real = tmp_path / "real"
    real.write_bytes(b"data")
    link = tmp_path / "link"
    link.symlink_to(real)
    with pytest.raises(OSError):
        fingerprint(link)


def test_python_compiler_builds_without_executing_source(tmp_path):
    import io
    import json
    import subprocess
    import sys
    import tarfile
    import zipfile
    from nexus.developer_build import COMPILE_SCRIPT
    with tarfile.open(tmp_path / "source.tar", "w") as archive:
        data = b"raise RuntimeError('must never execute')\n"
        entry = tarfile.TarInfo("sample.py")
        entry.size = len(data)
        archive.addfile(entry, io.BytesIO(data))
    # Exercise the trusted compiler logic in a synthetic directory, not the sandbox.
    script = COMPILE_SCRIPT.replace("/out/", str(tmp_path) + "/")
    result = subprocess.run([sys.executable, "-I", "-S", "-c", script], capture_output=True, check=True, timeout=10)
    assert json.loads(result.stdout)["files"] == 1
    with zipfile.ZipFile(tmp_path / "bytecode.zip") as artifact:
        assert artifact.namelist() == ["sample.pyc"]
        import importlib.util
        assert artifact.read("sample.pyc")[:4] == importlib.util.MAGIC_NUMBER


def test_python_compiler_rejects_archive_symlinks(tmp_path):
    import subprocess
    import sys
    import tarfile
    from nexus.developer_build import COMPILE_SCRIPT
    with tarfile.open(tmp_path / "source.tar", "w") as archive:
        entry = tarfile.TarInfo("sample.py")
        entry.type = tarfile.SYMTYPE
        entry.linkname = "/etc/passwd"
        archive.addfile(entry)
    result = subprocess.run([sys.executable, "-I", "-S", "-c",
                             COMPILE_SCRIPT.replace("/out/", str(tmp_path) + "/")],
                            capture_output=True, timeout=10)
    assert result.returncode != 0


def _source_tar(entries):
    import io
    import tarfile
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, data in entries:
            entry = tarfile.TarInfo(name)
            if isinstance(data, str):
                entry.type = tarfile.SYMTYPE
                entry.linkname = data
                archive.addfile(entry)
            else:
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
    return buffer.getvalue()


def test_source_import_regular_files(tmp_path):
    from nexus.developer_import import unpack_source
    dest = tmp_path / "staging"
    dest.mkdir(mode=0o700)
    data = _source_tar([("src/main.py", b"print(1)"), ("README.md", b"hello")])
    assert unpack_source(data, dest, lambda: None) == {"files": 2, "bytes": 13}
    assert (dest / "src/main.py").read_bytes() == b"print(1)"
    assert (dest / "README.md").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("name", ["../outside", "/absolute", ".git/config", "src/.GIT/hooks/x"])
def test_source_import_rejects_unsafe_paths(tmp_path, name):
    from nexus.developer_import import unpack_source
    dest = tmp_path / "staging"
    dest.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="Unsafe source path"):
        unpack_source(_source_tar([(name, b"x")]), dest, lambda: None)
    assert not (tmp_path / "outside").exists()


def test_source_import_rejects_links_and_duplicates(tmp_path):
    from nexus.developer_import import unpack_source
    for index, entries in enumerate([[("link", "/etc/passwd")], [("file", b"a"), ("./file", b"b")]]):
        dest = tmp_path / str(index)
        dest.mkdir(mode=0o700)
        with pytest.raises(ValueError):
            unpack_source(_source_tar(entries), dest, lambda: None)


def test_source_import_rejects_large_file_and_cancellation(tmp_path):
    from nexus.developer_import import unpack_source, MAX_FILE
    dest = tmp_path / "staging"
    dest.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        unpack_source(_source_tar([("big", b"x"*(MAX_FILE+1))]), dest, lambda: None)
    def stop():
        raise PermissionError("Guardian stopped")
    with pytest.raises(PermissionError):
        unpack_source(_source_tar([("file", b"x")]), dest, stop)
    assert not list(dest.iterdir())


def test_source_import_reads_bounded_file_and_hash(tmp_path):
    import hashlib
    from nexus.developer_import import read_source_archive
    path = tmp_path / "source.tar"
    data = _source_tar([("file", b"x")])
    path.write_bytes(data)
    assert read_source_archive(path) == (data, hashlib.sha256(data).hexdigest())
    link = tmp_path / "link.tar"
    link.symlink_to(path)
    with pytest.raises(OSError):
        read_source_archive(link)


def _text_patch(path="sample.py"):
    return (f"diff --git a/{path} b/{path}\n"
            f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-old\n+new\n").encode()


def test_patch_validation_and_hash(tmp_path):
    import hashlib
    from nexus.developer_patch import read_patch
    path = tmp_path / "change.diff"
    data = _text_patch()
    path.write_bytes(data)
    assert read_patch(path) == (data, hashlib.sha256(data).hexdigest(), ["sample.py"])


@pytest.mark.parametrize("path", ["../escape", ".git/config", "a/.GIT/hooks/x", "/absolute"])
def test_patch_rejects_unsafe_paths(path):
    from nexus.developer_patch import inspect_patch
    with pytest.raises(ValueError):
        inspect_patch(_text_patch(path))


@pytest.mark.parametrize("metadata", ["new file mode 120000", "old mode 100644", "GIT binary patch", "rename from sample.py"])
def test_patch_rejects_unsupported_metadata(metadata):
    from nexus.developer_patch import inspect_patch
    patch = _text_patch().replace(b"--- a/", metadata.encode() + b"\n--- a/", 1)
    with pytest.raises(ValueError):
        inspect_patch(patch)


def test_patch_rejects_duplicate_and_terminal_escape():
    from nexus.developer_patch import inspect_patch
    for data in (_text_patch()*2, _text_patch().replace(b"+new", b"+\x1b[31m")):
        with pytest.raises(ValueError):
            inspect_patch(data)


@pytest.mark.parametrize("kind,name", [("area", "coding"), ("agent", "developer")])
def test_developer_availability_blocks_and_invalidates(kind, name, tmp_path):
    from nexus.schema import initialize_schema
    from nexus.agent_controls import AgentControls
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.developer_sandbox import guardian_ticket, operation_scope, require_ticket
    path = tmp_path / "foundation.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"developer.execute"})))
    controls = AgentControls(path)
    with operation_scope(guardian) as ticket:
        controls.set(kind, name, False)
        with pytest.raises(PermissionError):
            require_ticket(guardian, ticket)
        controls.set(kind, name, True)
        with pytest.raises(PermissionError):
            require_ticket(guardian, guardian_ticket(guardian))
    with operation_scope(guardian) as ticket:
        require_ticket(guardian, ticket)


def test_disabled_developer_never_launches_task(tmp_path, monkeypatch):
    from nexus.schema import initialize_schema
    from nexus.agent_controls import AgentControls
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus import developer_sandbox as sandbox
    path = tmp_path / "foundation.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"developer.execute"})))
    controls = AgentControls(path)
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    workspace = root / "sample"
    workspace.mkdir()
    controls.set("area", "coding", False)
    monkeypatch.setattr(sandbox, "run_isolated", lambda *a, **k: pytest.fail("Disabled task launched"))
    with pytest.raises(PermissionError, match="coding area disabled"):
        sandbox.run_task(workspace, root, "git-status", guardian, True)
    assert controls.enabled("planner")


def test_developer_availability_does_not_grant_guardian_permission(tmp_path):
    from nexus.schema import initialize_schema
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.developer_sandbox import operation_scope
    path = tmp_path / "foundation.db"
    initialize_schema(path)
    with pytest.raises(PermissionError):
        with operation_scope(RuntimeGuardian(path, Policy())):
            pytest.fail("Guardian permission bypassed")


def test_bundle_header_requires_selected_standalone_branch():
    from nexus.developer_bundle import bundle_head
    head = "a"*40
    data = ("# v2 git bundle\n" + head + " refs/heads/main\n\nPACK").encode()
    assert bundle_head(data, "main") == head
    for invalid in (data.replace(b"v2", b"v3"), data.replace(b"refs/heads/main", b"refs/heads/other"),
                    data.replace(head.encode(), b"-" + head.encode()),
                    data.replace(b"PACK", b"FAIL")):
        with pytest.raises(ValueError):
            bundle_head(invalid, "main")
    with pytest.raises(ValueError):
        bundle_head(data, "../main")


def test_bundle_checkout_tree_limits():
    from nexus.developer_bundle import validate_checkout_tree
    entry = "100644 blob " + "a"*40 + " 5\tfile.py\0"
    assert validate_checkout_tree(entry) == {"files": 1, "bytes": 5}
    for invalid in (entry.replace("100644", "120000"), entry.replace("100644", "160000"),
                    entry.replace("file.py", ".git/config"), entry.replace("file.py", "../escape"),
                    entry.replace(" 5\t", " 1048577\t"), entry*2):
        with pytest.raises(ValueError):
            validate_checkout_tree(invalid)


def test_bundle_header_from_real_git(tmp_path):
    import subprocess
    from nexus.developer_bundle import read_bundle
    repo = tmp_path / "source"
    repo.mkdir()
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@localhost",
                                        "-C", str(repo), *args], stderr=subprocess.STDOUT).decode().strip()
    git("init", "--initial-branch=main", "--object-format=sha1")
    (repo / "file.py").write_text("print(1)\n")
    git("add", "file.py")
    git("commit", "-m", "first")
    (repo / "file.py").write_text("print(2)\n")
    git("commit", "-am", "second")
    bundle = tmp_path / "history.bundle"
    git("bundle", "create", "--version=2", str(bundle), "main")
    _, digest, head = read_bundle(bundle, "main")
    assert head == git("rev-parse", "HEAD")
    assert len(digest) == 64


def test_merge_preview_parses_conflicts():
    from nexus.developer_conflicts import parse_merge_preview
    tree = "a"*40
    assert parse_merge_preview(tree + "\0file.py\0\0message") == (tree, ["file.py"])
    assert parse_merge_preview(tree + "\0") == (tree, [])
    with pytest.raises(ValueError):
        parse_merge_preview(tree + "\0../escape\0\0")
    with pytest.raises(ValueError):
        parse_merge_preview(tree + "\0file.py\0file.py\0")


def test_conflict_resolution_requires_exact_parents():
    from nexus.developer_conflicts import review_resolution
    base, other, candidate = "a"*40, "b"*40, "c"*40
    def git(*args):
        return " ".join((candidate, base, other)) if args[0] == "rev-list" else args[-1].split("^")[0]
    assert review_resolution(git, base, other, candidate)["candidate_sha"] == candidate
    with pytest.raises(ValueError, match="both exact parents"):
        review_resolution(git, other, base, candidate)
    with pytest.raises(ValueError):
        review_resolution(git, base, base, candidate)


def test_resolution_input_rejects_extra_fields():
    from nexus.developer_conflicts import resolution_input
    import json
    data = dict(base="a"*40, other="b"*40, candidate="c"*40)
    assert resolution_input(json.dumps(data)) == data
    with pytest.raises(ValueError):
        resolution_input(json.dumps(dict(data, branch="main")))
    with pytest.raises(ValueError):
        resolution_input(json.dumps(dict(data, candidate="HEAD")))


def test_native_review_text_binds_exact_diff_and_escapes_controls():
    import hashlib
    from nexus.developer_native_review import review_text
    diff = "+hello\x1b[31m\n"
    text, digest = review_text("sample", "a"*40, "b"*40, diff)
    assert digest == hashlib.sha256(diff.encode()).hexdigest()
    assert "\x1b" not in text and r"\x1b" in text
    assert "a"*40 in text and "b"*40 in text


@pytest.mark.parametrize("diff", ["", "GIT binary patch", "\ufffd", "x"*(128*1024+1)])
def test_native_review_rejects_unsupported_diff(diff):
    from nexus.developer_native_review import review_text
    with pytest.raises(ValueError):
        review_text("sample", "a"*40, "b"*40, diff)


def test_native_review_persists_bound_refs(tmp_path):
    path = tmp_path / "developer.db"
    path.touch()
    store = DeveloperStore(path)
    result = store.create_native_review("sample", "a"*40, "b"*40, "c"*64)
    assert store.approved_review(result["id"]) == {"workspace": "sample", "base_sha": "a"*40, "head_sha": "b"*40}
    assert "native-approve" in store.history(result["id"])[0]["event"]
    with pytest.raises(ValueError):
        store.bind_review(result["id"], "sample", "a"*40, "d"*40)


def test_native_confirm_fails_without_display(tmp_path, monkeypatch):
    from nexus.developer_native_review import native_confirm
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    with pytest.raises(PermissionError):
        native_confirm(tmp_path, "review", lambda: None)


def test_native_review_model_rejects_client_confirmation():
    from nexus.developer_api import NativeReview
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        NativeReview(workspace="sample", base_sha="a"*40, head_sha="b"*40, confirmed=True)


def test_conflict_editor_stage_identity_and_restrictions():
    from nexus.developer_conflict_editor import parse_stages, identity
    path = "src/main.py"
    output = "".join(f"100644 {sha*40} {i}\t{path}\0" for i, sha in enumerate("abc", 1))
    stages = parse_stages(output, path)
    assert stages == {"1": "a"*40, "2": "b"*40, "3": "c"*40}
    assert identity("sample", path, "d"*40, "e"*40, stages) != identity("sample", path, "e"*40, "d"*40, stages)
    for bad in (output.replace("100644", "120000"), output.split("\0")[0]+"\0", output.replace(path, "../escape")):
        with pytest.raises(ValueError):
            parse_stages(bad, path)


def test_conflict_editor_preview_exact_bytes():
    import hashlib
    from nexus.developer_conflict_editor import preview_text, text_bytes
    snapshot = dict(workspace="sample", path="file.py", head="a"*40, other="b"*40,
                    identity="c"*64, base="base\n", ours="ours\n", theirs="theirs\n")
    text, digest, raw = preview_text(snapshot, "resolved\n")
    assert raw == b"resolved\n" and digest == hashlib.sha256(raw).hexdigest()
    assert all(v in text for v in ("base", "ours", "theirs", "resolved"))
    for bad in ("\0", "\ufffd", "x"*16385):
        with pytest.raises(ValueError):
            text_bytes(bad)


def test_native_source_identity():
    import hashlib
    from nexus.developer_native_build import source_bytes
    source = b"int main(void) { return 0; }\n"
    blob = hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest()
    assert source_bytes(source.decode(), blob, len(source)) == source
    with pytest.raises(ValueError):
        source_bytes(source.decode(), "a"*40, len(source))


def test_native_package_with_real_compiler(tmp_path):
    import hashlib
    import shutil
    import subprocess
    import tarfile
    import platform
    from nexus.developer_native_build import CC, package_native, verify_native, elf_arch
    if not shutil.which("cc") or platform.machine() not in {"x86_64", "aarch64"}:
        pytest.skip("Native C compiler unavailable")
    source = b"int main(void) { return 0; }\n"
    blob = hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest()
    argv = [str(tmp_path / "program") if x == "/out/program" else x for x in CC]
    result = subprocess.run(argv, input=source, capture_output=True, check=True, timeout=10, cwd=tmp_path)
    version = subprocess.check_output(["/usr/bin/cc", "--version"], text=True).splitlines()[0]
    manifest = package_native(tmp_path, "sample", "a"*40, blob, version, result.stderr.decode())
    assert verify_native(tmp_path, manifest) == manifest
    assert manifest["architecture"] == elf_arch(tmp_path / "program")
    with tarfile.open(tmp_path / "package.tar") as archive:
        assert archive.getnames() == ["bin/program"]
    (tmp_path / "build.log").write_text("changed")
    with pytest.raises(ValueError):
        verify_native(tmp_path, manifest)


def test_native_package_rejects_non_elf(tmp_path):
    from nexus.developer_native_build import elf_arch
    path = tmp_path / "program"
    path.write_bytes(b"not elf")
    with pytest.raises(ValueError):
        elf_arch(path)


def test_multifile_source_set_rejects_unsafe_or_missing_main():
    from nexus.developer_multifile import source_set
    main = "100644 blob " + "a"*40 + " 10\tmain.c\0"
    helper = "100644 blob " + "b"*40 + " 8\tsrc/helper.c\0"
    assert [e["path"] for e in source_set(helper+main)] == ["main.c", "src/helper.c"]
    for bad in (helper, main+main, main+helper.replace("100644", "120000"),
                main+helper.replace("src/helper.c", "src/../bad.c")):
        with pytest.raises(ValueError):
            source_set(bad)


def test_multifile_staging_compiles_exact_blobs(tmp_path):
    import hashlib
    import subprocess
    import shutil
    import platform
    from nexus.developer_multifile import stage_sources, compiler_argv
    from nexus.developer_native_build import package_native, verify_native
    if not shutil.which("cc") or platform.machine() not in {"x86_64", "aarch64"}:
        pytest.skip("Native C compiler unavailable")
    source = tmp_path / "source"
    source.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    data = {"main.c": '#include "helper.h"\nint main(void){return helper();}\n',
            "src/helper.c": '#include "helper.h"\nint helper(void){return 0;}\n',
            "include/helper.h": "int helper(void);\n"}
    blobs = {}
    entries = []
    for name, value in data.items():
        raw = value.encode()
        sha = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        blobs[sha] = value
        entries.append({"path": name, "blob": sha, "bytes": len(raw)})
    stage_sources(source, entries, blobs.__getitem__, lambda: None)
    argv = [arg.replace("/workspace", str(source)).replace("/out/program", str(out/"program"))
            for arg in compiler_argv(entries)]
    result = subprocess.run(argv, cwd=source, capture_output=True, check=True, timeout=10)
    main = next(e["blob"] for e in entries if e["path"] == "main.c")
    manifest = package_native(out, "sample", "a"*40, main, "test cc", result.stderr.decode(), sources=entries)
    assert manifest["version"] == 2
    assert verify_native(out, manifest) == manifest
    manifest["argv"].append("-shared")
    with pytest.raises(ValueError):
        verify_native(out, manifest)


def test_review_approval_rejects_rebound_references(tmp_path):
    path = tmp_path / "developer.db"
    path.touch()
    store = DeveloperStore(path)
    key = store.create("review", "Review", "Local change")
    store.bind_review(key, "sample", "a"*40, "b"*40)
    store.change(key, "open", "")
    store.bind_review(key, "sample", "a"*40, "c"*40)
    with pytest.raises(PermissionError):
        store.approve_bound_review(key, "sample", "a"*40, "b"*40, "stale")
    assert store.list()[0]["state"] == "open"
    store.approve_bound_review(key, "sample", "a"*40, "c"*40, "exact")
    assert store.approved_review(key)["head_sha"] == "c"*40


@pytest.mark.parametrize("log,expected", [
    ("Ran 0 tests in 0.000s\n\nOK\n", False),
    ("Ran 1 test in 0.001s\n\nOK\n", True),
    ("Ran 12 tests in 0.025s\n\nOK\n", True),
    ("OK\n", False),
    ("Ran 1 test in 0.001s\nRan 2 tests in 0.002s\n", False),
])
def test_positive_unittest_count(log, expected):
    from nexus.developer_sandbox import positive_unittest_count
    assert positive_unittest_count(log) is expected


def test_poll_ticket_does_not_write_audit(tmp_path):
    from nexus.schema import initialize_schema
    from nexus.guardian import RuntimeGuardian, Policy
    from nexus.developer_sandbox import guardian_ticket, poll_ticket
    path = tmp_path / "foundation.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"developer.execute"})))
    ticket = guardian_ticket(guardian)
    before = guardian.audit()
    for _ in range(20):
        poll_ticket(guardian, ticket)
    assert guardian.audit() == before


def test_python_tests_require_native_confirmation(tmp_path, monkeypatch):
    from nexus import developer_sandbox as sandbox
    from nexus import developer_native_review as native
    from nexus.schema import initialize_schema
    from nexus.guardian import RuntimeGuardian, Policy
    path = tmp_path / "foundation.db"
    initialize_schema(path)
    guardian = RuntimeGuardian(path, Policy(allowed=frozenset({"developer.execute"}),
                                            approval_required=frozenset({"developer.test.run"})))
    store = DeveloperStore(path)
    root = tmp_path / "workspaces"
    root.mkdir(mode=0o700)
    workspace = root / "sample"
    workspace.mkdir()
    def fake_run(workspace, root, argv, guardian, confirmed):
        if "rev-parse" in argv:
            return {"exit_code": 0, "log": "a"*40}
        if "status" in argv:
            return {"exit_code": 0, "log": ""}
        pytest.fail("Project code executed before native approval")
    def deny(*args, **kwargs):
        raise PermissionError("cancelled")
    monkeypatch.setattr(sandbox, "run_isolated", fake_run)
    monkeypatch.setattr(native, "native_confirm", deny)
    with pytest.raises(PermissionError, match="cancelled"):
        sandbox.run_task(workspace, root, "python-tests", guardian, True, store=store)
    assert store.runs() == []
