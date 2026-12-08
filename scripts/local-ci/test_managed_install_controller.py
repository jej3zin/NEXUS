"""Controller checks use disposable roots; no real systemd actions."""
import importlib.util
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
spec = importlib.util.spec_from_file_location("managed_install", HERE / "managed-install.py")
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)

from nexus.guardian import Policy
from nexus.guardian_storage import provision_guardian
from nexus.schema import initialize_schema
from nexus.local_update_policy import Candidate
from nexus.local_update_guardian import scope

C = Candidate("a" * 40, "b" * 40)


def test_controller_adopts_provisioned_shared_guardian(tmp_path):
    legacy, security = tmp_path / "legacy", tmp_path / "security"
    legacy.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    db = legacy / "nexus.db"
    initialize_schema(db)
    owner = provision_guardian(security, db, Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"})),
        confirmed_quiesced=True)
    guardian = controller.controller_guardian(security)
    assert guardian.shared_control
    with pytest.raises(PermissionError):
        guardian.approve(controller.ACTION, scope(C))
    owner.set_stopped(False)
    token = guardian.approve(controller.ACTION, scope(C))
    owner.set_stopped(True)
    owner.set_stopped(False)
    with pytest.raises(PermissionError):
        guardian.require(controller.ACTION, scope=scope(C), approval=token)


def test_controller_refuses_unprovisioned_security(tmp_path):
    security = tmp_path / "security"
    security.mkdir(mode=0o700)
    with pytest.raises(FileNotFoundError):
        controller.controller_guardian(security)
    assert not list(security.iterdir())


def test_stale_candidate_denied_before_evidence_or_service_calls(tmp_path, monkeypatch):
    root = tmp_path / "managed"
    (root / "releases" / C.head_sha).mkdir(parents=True)
    (root / "current").symlink_to("releases/" + C.head_sha)
    monkeypatch.setattr(controller, "approved_release", lambda *_: pytest.fail("stale release checked"))
    with pytest.raises(PermissionError, match="Stale installation base"):
        controller.evidence_for(root, C, tmp_path / "missing.json")


def test_review_required_before_reading_report(tmp_path):
    with pytest.raises(PermissionError, match="Explicit code"):
        controller.verify_staged(tmp_path, C, tmp_path / "missing.json",
            report_sha256="", executor_sha256="", seed_sha256="", artifact_sha256="",
            reviewed=False)


@pytest.mark.parametrize("kind", ["modified", "symlink", "hardlink", "public_write", "directory_link"])
def test_installed_definition_rejects_unsafe_identity(tmp_path, kind):
    import os
    reviewed = tmp_path / "reviewed"
    reviewed.write_bytes(b"trusted unit definition")
    directory = tmp_path / "installed"
    directory.mkdir()
    installed = directory / "helper"
    installed.write_bytes(reviewed.read_bytes())
    installed.chmod(0o600)
    controller.verify_installed_file(installed, reviewed)
    if kind == "modified":
        installed.write_bytes(b"altered unit definition")
    elif kind == "symlink":
        installed.unlink()
        installed.symlink_to(reviewed)
    elif kind == "hardlink":
        os.link(installed, directory / "other")
    elif kind == "public_write":
        installed.chmod(0o666)
    else:
        alias = tmp_path / "alias"
        alias.symlink_to(directory, target_is_directory=True)
        installed = alias / "helper"
    with pytest.raises(PermissionError):
        controller.verify_installed_file(installed, reviewed)


@pytest.fixture
def bootstrap_fixture(tmp_path, monkeypatch):
    from nexus.local_update_journal import UpdateJournal
    from release_integrity import tree_digest
    source = tmp_path / "clean-source"
    foundation = source / "nexus/foundation"
    for path in (source, source / "nexus", foundation):
        path.mkdir(mode=0o700)
    initialize_schema(foundation / "nexus.db")
    root, security = tmp_path / "managed", tmp_path / "security"
    root.mkdir(mode=0o700)
    security.mkdir(mode=0o700)
    owner = provision_guardian(security, foundation / "nexus.db", Policy(
        allowed=frozenset({"guardian.stop", "guardian.resume"})), confirmed_quiesced=True)
    owner.set_stopped(False)
    guardian = controller.controller_guardian(security)
    release = root / "releases" / C.head_sha
    release.parent.mkdir(mode=0o700)
    release.mkdir(mode=0o700)
    journal = UpdateJournal(tmp_path / "events.db")
    monkeypatch.setattr(controller.services, "require_inactive", lambda unit: None)
    monkeypatch.setattr(controller.services, "systemctl",
                        lambda *args: pytest.fail("bootstrap must not start or stop services"))
    monkeypatch.setattr(controller, "verify_staged",
                        lambda *args, **kwargs: (release, tree_digest(release)))

    def probe(root, release, state, sha, check):
        check()
        assert sha == C.head_sha
        assert (state / "nexus/foundation/nexus.db").is_file()
        assert not (root / "current").exists()

    monkeypatch.setattr(controller, "isolated_probe", probe)
    return root, security, source, owner, guardian, journal


def run_bootstrap(fixture):
    root, security, source, owner, guardian, journal = fixture
    return controller.bootstrap_reviewed(root, security, guardian, journal, C,
                                          root / "report.json", source_state=source)


def test_clean_bootstrap_selection_without_start(bootstrap_fixture):
    root, security, source, owner, guardian, journal = bootstrap_fixture
    result = run_bootstrap(bootstrap_fixture)
    assert controller.selected(root) == C.head_sha
    assert (result["state"] / "nexus/foundation/nexus.db").is_file()
    assert (source / "nexus/foundation/nexus.db").is_file()
    assert not (result["state"] / "nexus/foundation/api-token").exists()
    assert [entry["event"] for entry in journal.recent()] == ["backup_created", "approved"]
    with pytest.raises(FileExistsError, match="Managed selection"):
        run_bootstrap(bootstrap_fixture)


@pytest.mark.parametrize("failure", ["probe", "revoked"])
def test_bootstrap_failure_preserves_unselected_state(bootstrap_fixture, monkeypatch, failure):
    root, security, source, owner, guardian, journal = bootstrap_fixture

    def probe(*args):
        if failure == "probe":
            raise RuntimeError("injected health failure")
        owner.set_stopped(True)

    monkeypatch.setattr(controller, "isolated_probe", probe)
    with pytest.raises((RuntimeError, PermissionError)):
        run_bootstrap(bootstrap_fixture)
    assert not (root / "current").exists()
    assert (root / "state" / C.head_sha / "nexus/foundation/nexus.db").is_file()
    assert (source / "nexus/foundation/nexus.db").is_file()
    assert journal.recent()[0]["event"] == "blocked"


def test_bootstrap_cannot_resume_guardian(bootstrap_fixture):
    root, security, source, owner, guardian, journal = bootstrap_fixture
    owner.set_stopped(True)
    with pytest.raises(PermissionError, match="revoked"):
        run_bootstrap(bootstrap_fixture)
    assert not (root / "current").exists()
    assert not (root / "state").exists()
    assert guardian.status()["stopped"]
    assert not journal.recent()


@pytest.fixture
def installed_definitions(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import shutil
    home = tmp_path / "home"
    helpers = home / ".local/lib/nexus-local-ci"
    units = home / ".config/systemd/user"
    helpers.mkdir(parents=True)
    units.mkdir(parents=True)
    for name in ("launch-managed.py", "managed_services.py", "release_integrity.py"):
        shutil.copyfile(HERE / name, helpers / name)
    for unit in (controller.services.BACKEND, controller.services.DESKTOP):
        shutil.copyfile(HERE / unit, units / unit)
    monkeypatch.setattr(controller.Path, "home", staticmethod(lambda: home))
    settings = {"LoadState": "loaded", "DropInPaths": "", "NeedDaemonReload": "no"}
    environment = {}

    def systemctl(argv, **kwargs):
        assert argv[:2] == ["/usr/bin/systemctl", "--user"]
        if argv[2] == "show":
            unit = argv[3]
            fields = dict(settings, FragmentPath=str(units / unit))
        elif argv[2] == "show-environment":
            fields = environment
        else:
            pytest.fail("verification must not mutate systemd")
        return SimpleNamespace(stdout="".join(k + "=" + v + "\n" for k, v in fields.items()))

    monkeypatch.setattr(controller.subprocess, "run", systemctl)
    return settings, environment


def test_persistent_unit_definitions_match_reviewed_sources(installed_definitions):
    controller.check_units()


@pytest.mark.parametrize("key,value", [
    ("LoadState", "not-found"),
    ("DropInPaths", "/unexpected/override.conf"),
    ("NeedDaemonReload", "yes"),
])
def test_persistent_units_deny_unreviewed_manager_state(installed_definitions, key, value):
    settings, _ = installed_definitions
    settings[key] = value
    with pytest.raises(PermissionError, match="Unexpected managed unit"):
        controller.check_units()


def test_persistent_units_deny_conflicting_data_home(installed_definitions):
    _, environment = installed_definitions
    environment["XDG_DATA_HOME"] = "/unexpected/data"
    with pytest.raises(PermissionError, match="XDG_DATA_HOME"):
        controller.check_units()


@pytest.mark.parametrize("kind", ["valid", "integer", "duplicate", "extra"])
def test_staged_receipt_requires_exact_unambiguous_types(tmp_path, monkeypatch, kind):
    import json
    approvals = tmp_path / "approvals"
    approvals.mkdir(mode=0o700)
    path = approvals / (C.head_sha + ".json")
    expected = dict(base_sha=C.base_sha, head_sha=C.head_sha,
                    report_sha256="c"*64, executor_sha256="d"*64, seed_sha256="e"*64)
    artifact, digest = "f"*64, "1"*64
    receipt = dict(expected, artifact_sha256=artifact, release_sha256=digest,
                   review="explicit_local_operator", activation_allowed=False)
    if kind == "integer":
        receipt["activation_allowed"] = 0
    if kind == "extra":
        receipt["unexpected"] = True
    raw = json.dumps(receipt)
    if kind == "duplicate":
        raw = '{"activation_allowed":true,' + raw[1:]
    path.write_text(raw)
    path.chmod(0o600)
    monkeypatch.setattr(controller, "verify_report", lambda *a, **k: expected)
    monkeypatch.setattr(controller, "approved_release", lambda *a: (tmp_path, digest))
    options = dict(report_sha256="c"*64, executor_sha256="d"*64,
                   seed_sha256="e"*64, artifact_sha256=artifact, reviewed=True)
    if kind == "valid":
        assert controller.verify_staged(tmp_path,C,tmp_path/"report.json",**options) == (tmp_path,digest)
    else:
        with pytest.raises((PermissionError, ValueError)):
            controller.verify_staged(tmp_path,C,tmp_path/"report.json",**options)
