"""Recovery evidence is durable, bounded and never authorizes host mutations."""
import gzip
import io
import os
from pathlib import Path
import tarfile

import pytest

from nexus import developer_app_recovery as recovery
from nexus import developer_app_plan as planner
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_app_plan import local_db

LOCAL = "fixture 1-1\nglibc 2.42-1\n"
FILE = "fixture-1-1-x86_64.pkg.tar.gz"
RAW = b"old package fixture"
SHA = digest(RAW)


def reviewed(operation="remove", previous="1-1", *, log=LOCAL):
    body = {"version": 1, "provider": "pacman", "operation": operation,
            "target": "fixture" if operation == "remove" else FILE,
            "package_sha256": None if operation == "remove" else "a"*64,
            "packages": [{"name": "fixture", "version": "1-1" if operation == "remove" else "2-1",
                          "installed_version": previous}],
            "inventory_sha256": digest(log.encode()), "query_sha256": "b"*64,
            "read_only": True, "network": "disabled", "transaction_executed": False,
            "authorization_to_execute": False, "signature_verified": operation == "install"}
    if operation == "install":
        body.update(trust="explicit-pinned-key", signature_sha256="c"*64,
                    public_key_sha256="d"*64, approved_primary_fingerprint="A"*40,
                    signer_fingerprint="A"*40)
    return {**body, "plan_sha256": digest(recovery.encoded(body))}


def reseal(plan):
    body = {k: v for k, v in plan.items() if k != "plan_sha256"}
    return {**body, "plan_sha256": digest(recovery.encoded(body))}


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({recovery.ACTION, planner.ACTION})))
    return root, owner, guardian


@pytest.fixture
def query(worker, monkeypatch):
    calls = []
    monkeypatch.setattr(recovery, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(recovery, "cache_input", lambda *a: RAW)
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert not artifact and "--unshare-all" in command and "--clearenv" in command
        assert "--fsize=1048576" in command
        if command[-1] == "-Q":
            return {"exit_code": 0, "log": LOCAL}
        assert "-Qp" in command
        assert command[-1] == "/workspace/" + FILE
        stage = Path(command[command.index("/workspace") - 1])
        assert (stage / FILE).read_bytes() == RAW
        return {"exit_code": 0, "log": "fixture 1-1\n"}
    monkeypatch.setattr(recovery, "_execute_command", execute)
    return calls


def invoke(worker, plan=None, expected=None, *, confirm=lambda scope: True,
           prior_filename=FILE, prior_sha=SHA):
    plan = reviewed() if plan is None else plan
    return recovery.prepare_recovery(worker[0], worker[2], "sample", plan,
        plan["plan_sha256"] if expected is None else expected,
        prior_filename=prior_filename, prior_sha=prior_sha, confirm=confirm)


def target(worker):
    return worker[0] / "developer-app-recovery/sample"


@pytest.mark.parametrize("operation", ["remove", "install"])
def test_recovery_preserves_old_package_and_inventory(worker, query, operation):
    plan = reviewed(operation)
    scopes = []
    result = invoke(worker, plan, confirm=lambda scope: scopes.append(scope) or True)
    assert result["strategy"] == "review-reinstall"
    assert result["rollback_verified"] is False and result["authorization_to_execute"] is False
    assert result["prior_package"]["signature_verified"] is False
    assert result["prior_package"]["artifact"]["sha256"] == SHA
    assert (target(worker) / "prior-package").read_bytes() == RAW
    assert (target(worker) / "inventory.txt").read_text() == LOCAL
    assert recovery.verify_recovery(target(worker), result["receipt_sha256"])["plan"] == plan
    assert scopes == [f"apps-recovery:sample:{plan['plan_sha256']}:{FILE}:{SHA}"]
    assert len(query) == 2 and not worker[2].approvals
    with pytest.raises(FileExistsError):
        invoke(worker, plan)


def test_new_install_requires_no_prior_package(worker, query, monkeypatch):
    log = "glibc 2.42-1\n"
    plan = reviewed("install", None, log=log)
    monkeypatch.setattr(recovery, "_execute_command",
                        lambda *a, **kw: {"exit_code": 0, "log": log})
    monkeypatch.setattr(recovery, "cache_input", lambda *a: pytest.fail("no prior package"))
    result = invoke(worker, plan, prior_filename=None, prior_sha=None)
    assert result["strategy"] == "review-removal" and result["prior_package"] is None
    assert {p.name for p in target(worker).iterdir()} == {"inventory.txt", "receipt.json"}


@pytest.mark.parametrize("change", ["digest", "unsigned", "authorized", "protected", "same-version"])
def test_invalid_plan_never_confirms(worker, query, change):
    plan = reviewed("install")
    if change == "digest":
        plan["target"] = "other.pkg.tar.gz"
    elif change == "unsigned":
        plan["signature_verified"] = False
    elif change == "authorized":
        plan["authorization_to_execute"] = True
    elif change == "protected":
        plan["packages"][0]["name"] = "glibc"
    else:
        plan["packages"][0]["version"] = "1-1"
    if change != "digest":
        plan = reseal(plan)
    with pytest.raises((ValueError, PermissionError)):
        invoke(worker, plan, confirm=lambda scope: pytest.fail("invalid plan"))
    assert not query and not target(worker).exists()


def test_previous_package_required(worker, query):
    with pytest.raises(ValueError):
        invoke(worker, prior_filename=None, prior_sha=None,
               confirm=lambda scope: pytest.fail("missing package"))


def test_confirmation_denied_before_query(worker, query):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, confirm=lambda scope: False)
    assert not query and not target(worker).exists()


def test_confirmation_cannot_change_frozen_plan(worker, query):
    plan = reviewed()
    original = plan["plan_sha256"]
    def change(scope):
        plan["packages"][0]["name"] = "other"
        return True
    result = invoke(worker, plan, confirm=change)
    assert result["plan_sha256"] == original
    assert result["plan"]["packages"][0]["name"] == "fixture"


def test_stale_inventory_rejected(worker, query, monkeypatch):
    monkeypatch.setattr(recovery, "_execute_command",
                        lambda *a, **kw: {"exit_code": 0, "log": "fixture 3-1\n"})
    with pytest.raises(PermissionError, match="inventory differs"):
        invoke(worker)
    assert not target(worker).exists()


def test_wrong_prior_package_identity_rejected(worker, query, monkeypatch):
    real = recovery._execute_command
    def wrong(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "-Qp" in command:
            result["log"] = "fixture 2-1\n"
        return result
    monkeypatch.setattr(recovery, "_execute_command", wrong)
    with pytest.raises(ValueError, match="identity mismatch"):
        invoke(worker)
    assert not target(worker).exists()


def test_changed_prior_package_rejected(worker, query, monkeypatch):
    values = iter([RAW, b"changed"])
    monkeypatch.setattr(recovery, "cache_input", lambda *a: next(values))
    with pytest.raises(PermissionError, match="changed during"):
        invoke(worker)
    assert not target(worker).exists()


def test_revocation_before_publication(worker, query, monkeypatch):
    real = recovery._execute_command
    def revoke(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "-Qp" in command:
            worker[1].set_stopped(True)
        return result
    monkeypatch.setattr(recovery, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(worker)
    assert not target(worker).exists()


@pytest.mark.parametrize("file", ["receipt.json", "prior-package", "inventory.txt", "extra"])
def test_tampered_recovery_refused(worker, query, file):
    result = invoke(worker)
    (target(worker) / file).write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        recovery.verify_recovery(target(worker), result["receipt_sha256"])


@pytest.mark.parametrize("operation,after,status", [
    ("remove", LOCAL, "unchanged"),
    ("remove", "glibc 2.42-1\n", "expected-versions"),
    ("install", "fixture 2-1\nglibc 2.42-1\n", "expected-versions"),
    ("remove", "glibc 3-1\n", "unexpected-versions"),
    ("install", "fixture 2-1\nglibc 2.42-1\nother 1-1\n", "unexpected-versions")])
def test_reconcile_reports_versions_not_filesystem_health(operation, after, status):
    result = recovery.reconcile_inventory(reviewed(operation), LOCAL, after)
    assert result["status"] == status and result["filesystem_verified"] is False


def test_recovery_record_survives_managed_backup(worker, query):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    root = worker[0]
    result = invoke(worker)
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    restored = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    directory = restored / "nexus/foundation/developer-app-recovery/sample"
    assert recovery.verify_recovery(directory, result["receipt_sha256"])["plan"] == result["plan"]
    assert inventory(restored) == (files, dirs)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native Pacman recovery evidence gate")
def test_real_pacman_prior_package_recovery_evidence(worker, tmp_path, monkeypatch):
    database = local_db(tmp_path, monkeypatch)
    monkeypatch.setattr(recovery, "database_source", lambda: (1, 2, 3, 4))
    metadata = (b"pkgname = fixture\npkgbase = fixture\npkgver = 1-1\n"
                b"pkgdesc = Synthetic fixture\narch = x86_64\nsize = 1\n"
                b"builddate = 0\npackager = test\nxdata = pkgtype=pkg\ndepend = glibc\n")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        entry = tarfile.TarInfo(".PKGINFO")
        entry.size = len(metadata)
        tar.addfile(entry, io.BytesIO(metadata))
    raw = gzip.compress(buffer.getvalue(), mtime=0)
    monkeypatch.setattr(recovery, "cache_input", lambda *a: raw)
    before = {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    plan = planner.plan_apps(worker[0], worker[2], "remove", "fixture", confirm=lambda scope: True)
    result = invoke(worker, plan, prior_sha=digest(raw))
    assert recovery.verify_recovery(target(worker), result["receipt_sha256"])["prior_package"]["artifact"]["sha256"] == digest(raw)
    assert before == {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    assert not (database / "db.lck").exists()
    print("NATIVE DEVELOPER PACKAGE RECOVERY EVIDENCE: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, query, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(recovery.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == recovery.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, confirm=confirm)
    assert not query
    assert not target(worker).exists()
