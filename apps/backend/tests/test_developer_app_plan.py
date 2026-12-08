"""Print-only plans: synthetic contract fixtures and real Pacman dry runs."""
import gzip
import os
from pathlib import Path

import pytest

from nexus import developer_app_plan as plan
from nexus import developer_apps as apps
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile

FILE = "fixture-1-1-x86_64.pkg.tar.zst"
RAW = b"synthetic cache bytes for adapter only"
SHA = digest(RAW)
LOCAL = "fixture 1-1\nglibc 2.42-1\n"


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({plan.ACTION})))
    return root, owner, guardian


@pytest.fixture
def query(worker, monkeypatch):
    calls = []
    monkeypatch.setattr(plan, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(plan, "cache_input", lambda name, sha: RAW)
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert not artifact and "--bind" not in command
        assert "--unshare-all" in command and "--clearenv" in command
        assert "--fsize=1048576" in command
        if command[-1] == "-Q":
            return {"exit_code": 0, "log": LOCAL}
        assert "--print" in command and "--print-format" in command
        assert "%n %v" in command
        if "-R" in command:
            assert command[-1] == "fixture"
            return {"exit_code": 0, "log": "checking dependencies...\nfixture 1-1\n"}
        assert "-U" in command and command[-1] == "/package/" + FILE
        stage = Path(command[command.index("/package") - 1])
        assert (stage / FILE).read_bytes() == RAW
        return {"exit_code": 0, "log": "loading packages...\nfixture 2-1\n"}
    monkeypatch.setattr(plan, "_execute_command", execute)
    return calls


def invoke(worker, operation="remove", target="fixture", expected_sha=None,
           confirm=lambda scope: True):
    return plan.plan_apps(worker[0], worker[2], operation, target,
                          expected_sha=expected_sha, confirm=confirm)


@pytest.mark.parametrize("operation", ["remove", "install"])
def test_plan_is_read_only_and_records_previous_version(worker, query, operation):
    scopes = []
    target, sha = ("fixture", None) if operation == "remove" else (FILE, SHA)
    result = invoke(worker, operation, target, sha, lambda scope: scopes.append(scope) or True)
    assert result["packages"] == [{"name": "fixture",
                                   "version": "1-1" if operation == "remove" else "2-1",
                                   "installed_version": "1-1"}]
    assert result["transaction_executed"] is False
    assert result["authorization_to_execute"] is False and result["signature_verified"] is False
    assert result["read_only"] is True and result["network"] == "disabled"
    assert scopes == [f"apps-plan:{operation}:{target}:{sha or 'local-db'}:print-only"]
    assert len(query) == 2 and not worker[2].approvals
    assert len(result["plan_sha256"]) == 64
    assert not list(worker[0].parents[3].glob(".developer-app-plan-*"))


@pytest.mark.parametrize("operation,target,sha", [
    ("remove", "pacman", None), ("remove", "-Rdd", None),
    ("remove", "a/b", None), ("remove", "fixture", SHA),
    ("install", "../fixture.pkg.tar.zst", SHA), ("install", FILE, None),
    ("install", FILE, "invalid"), ("upgrade", "fixture", None)])
def test_invalid_request_never_confirms(worker, query, operation, target, sha):
    with pytest.raises((ValueError, PermissionError)):
        invoke(worker, operation, target, sha, lambda scope: pytest.fail("invalid request"))
    assert not query


@pytest.mark.parametrize("log", ["fixture 1-1\nother 1-1\n", "other 1-1\n", "",
                                 "fixture 1-1\nwarning: unexpected\n"])
def test_unexpected_removal_plan_is_refused(log):
    with pytest.raises(ValueError):
        plan.parse_plan(log, "remove", "fixture")


def test_install_cannot_target_protected_package():
    with pytest.raises(PermissionError):
        plan.parse_plan("glibc 2.42-1\n", "install", FILE)


def test_confirmation_denied_before_query(worker, query):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, confirm=lambda scope: False)
    assert not query


def test_revocation_during_confirmation(worker, query):
    def revoke(scope):
        worker[1].set_stopped(True)
        worker[1].set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        invoke(worker, confirm=revoke)
    assert not query


def test_dependency_refusal_is_not_a_plan(worker, query, monkeypatch):
    real = plan._execute_command
    def blocked(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "-R" in command:
            return {"exit_code": 1, "log": "error: breaks dependency\n"}
        return result
    monkeypatch.setattr(plan, "_execute_command", blocked)
    with pytest.raises(ValueError, match="breaks dependency"):
        invoke(worker)


def test_database_change_invalidates_plan(worker, query, monkeypatch):
    values = iter([(1, 2, 3, 4), (1, 2, 3, 4), (1, 2, 9, 4)])
    monkeypatch.setattr(plan, "database_source", lambda: next(values))
    with pytest.raises(PermissionError, match="database changed"):
        invoke(worker)


def test_cache_change_invalidates_plan(worker, query, monkeypatch):
    values = iter([RAW, b"changed"])
    monkeypatch.setattr(plan, "cache_input", lambda *a: next(values))
    with pytest.raises(PermissionError, match="Cached package changed"):
        invoke(worker, "install", FILE, SHA)


def test_revocation_after_query_invalidates_plan(worker, query, monkeypatch):
    real = plan._execute_command
    def revoke(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "-R" in command:
            worker[1].set_stopped(True)
        return result
    monkeypatch.setattr(plan, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(worker)


def test_removal_version_must_match_inventory(worker, query, monkeypatch):
    real = plan._execute_command
    def changed(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "-R" in command:
            result["log"] = "fixture 3-1\n"
        return result
    monkeypatch.setattr(plan, "_execute_command", changed)
    with pytest.raises(PermissionError, match="differs from local inventory"):
        invoke(worker)


def local_db(tmp_path, monkeypatch):
    """Private synthetic ALPM database; no mutation of real host package DB."""
    database = tmp_path / "pacman"
    local = database / "local"
    local.mkdir(parents=True)
    # ALPM DB version 9 is used by Pacman 7.
    (local / "ALPM_DB_VERSION").write_text("9\n")
    for name, version, depends in (("fixture", "1-1", "glibc"), ("glibc", "2.42-1", "")):
        entry = local / f"{name}-{version}"
        entry.mkdir()
        content = (f"%NAME%\n{name}\n\n%VERSION%\n{version}\n\n"
                   f"%DESC%\nTest fixture\n\n%ARCH%\nx86_64\n\n%SIZE%\n1\n\n%REASON%\n0\n\n")
        if depends:
            content += f"%DEPENDS%\n{depends}\n\n"
        (entry / "desc").write_text(content)
        (entry / "files").write_text("%FILES%\n\n")
    monkeypatch.setattr(apps, "DATABASE", database)
    monkeypatch.setattr(plan, "database_source", lambda: (1, 2, 3, 4))
    return database


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit real print-only Pacman gate required")
def test_real_pacman_removal_preview(worker, tmp_path, monkeypatch):
    database = local_db(tmp_path, monkeypatch)
    before = (database / "local/fixture-1-1/desc").read_bytes()
    result = invoke(worker)
    assert result["packages"] == [{"name": "fixture", "version": "1-1",
                                   "installed_version": "1-1"}]
    assert (database / "local/fixture-1-1/desc").read_bytes() == before
    assert not (database / "db.lck").exists()
    print("NATIVE DEVELOPER PACMAN REMOVE PREVIEW: PASS", flush=True)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit real print-only Pacman gate required")
def test_real_pacman_refuses_unsigned_install_preview(worker, tmp_path, monkeypatch):
    import io
    import tarfile
    database = local_db(tmp_path, monkeypatch)
    # Deliberately unsigned fixture: the actual planner must refuse it.
    metadata = (b"pkgname = newfixture\npkgbase = newfixture\npkgver = 1-1\n"
                b"pkgdesc = Synthetic fixture\narch = x86_64\nsize = 1\n"
                b"builddate = 0\npackager = test\nxdata = pkgtype=pkg\ndepend = glibc\n")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        entry = tarfile.TarInfo(".PKGINFO")
        entry.size = len(metadata)
        tar.addfile(entry, io.BytesIO(metadata))
    raw = gzip.compress(buffer.getvalue(), mtime=0)
    filename = "newfixture-1-1-x86_64.pkg.tar.gz"
    monkeypatch.setattr(plan, "cache_input", lambda name, sha: raw)
    before = {p.relative_to(database): p.read_bytes()
              for p in database.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="package missing required signature"):
        invoke(worker, "install", filename, digest(raw))
    after = {p.relative_to(database): p.read_bytes()
             for p in database.rglob("*") if p.is_file()}
    assert after == before
    assert not (database / "local/newfixture-1-1").exists()
    assert not (database / "db.lck").exists()
    assert not worker[2].approvals
    assert not list(worker[0].parents[3].glob(".developer-app-plan-*"))
    print("NATIVE DEVELOPER PACMAN UNSIGNED PACKAGE REFUSAL: PASS", flush=True)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native reverse dependency gate required")
def test_real_pacman_refuses_breaking_dependency(worker, tmp_path, monkeypatch):
    database = local_db(tmp_path, monkeypatch)
    dependent = database / "local/dependent-1-1"
    dependent.mkdir()
    (dependent / "desc").write_text(
        "%NAME%\ndependent\n\n%VERSION%\n1-1\n\n%DESC%\nTest fixture\n\n"
        "%ARCH%\nx86_64\n\n%SIZE%\n1\n\n%REASON%\n0\n\n%DEPENDS%\nfixture\n\n")
    (dependent / "files").write_text("%FILES%\n\n")
    with pytest.raises(ValueError, match="Pacman plan refused"):
        invoke(worker)
    assert (database / "local/fixture-1-1/desc").is_file()
    assert (dependent / "desc").is_file()
    assert not (database / "db.lck").exists()
    print("NATIVE DEVELOPER PACMAN DEPENDENCY REFUSAL: PASS", flush=True)


def test_unsigned_package_refusal_does_not_return_a_plan(worker, query, monkeypatch):
    real = plan._execute_command
    def reject(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "-U" in command:
            return {"exit_code": 1, "log": "error: package missing required signature\n"}
        return result
    monkeypatch.setattr(plan, "_execute_command", reject)
    with pytest.raises(ValueError, match="package missing required signature"):
        invoke(worker, "install", FILE, SHA)
    assert not worker[2].approvals
    assert not list(worker[0].parents[3].glob(".developer-app-plan-*"))


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, query, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(plan.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == plan.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, confirm=confirm)
    assert not query
