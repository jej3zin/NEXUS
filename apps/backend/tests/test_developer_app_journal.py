"""Package intent survives release-state recovery; observations are not commits."""
import os
from pathlib import Path

import pytest

from nexus import developer_app_journal as journal
from nexus import developer_app_recovery as recovery
from nexus import developer_recovery_signature as attest
from nexus import developer_app_plan as planner
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_app_recovery import query, invoke as prepare, reviewed, LOCAL
from test_developer_recovery_signature import prepared, verifier, invoke as sign
from test_developer_app_signature import signed_fixture, FILE
from test_developer_app_plan import local_db


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({recovery.ACTION, attest.ACTION, planner.ACTION,
                                    journal.PREPARE_ACTION, journal.OBSERVE_ACTION})))
    return root, owner, guardian


@pytest.fixture
def proof(worker, prepared, verifier):
    return sign(worker, prepared)


@pytest.fixture
def live(worker, proof, monkeypatch):
    calls = []
    monkeypatch.setattr(journal, "database_source", lambda: (1, 2, 3, 4))
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert command[-1] == "-Q" and "--unshare-all" in command
        assert not artifact and "--bind" not in command
        return {"exit_code": 0, "log": LOCAL}
    monkeypatch.setattr(journal, "_execute_command", execute)
    return calls


def begin(worker, prepared, proof, *, confirm=lambda scope: True, **overrides):
    args = {"attestation_name": "verified", "expected_attestation": proof["receipt_sha256"]}
    args.update(overrides)
    return journal.prepare_intent(worker[0], worker[2], "sample-intent", "sample",
        prepared["receipt_sha256"], confirm=confirm, **args)


def observe(worker, intent, *, confirm=lambda scope: True):
    return journal.observe_intent(worker[0], worker[2], "sample-intent",
                                  intent["intent_sha256"], confirm=confirm)


def dirs(worker):
    root = worker[0].parents[3] / "developer-app-journal"
    return root / "intent-sample-intent", root / "observation-sample-intent"


def test_intent_independent_immutable_and_not_authority(worker, prepared, proof, live):
    scopes = []
    result = begin(worker, prepared, proof, confirm=lambda s: scopes.append(s) or True)
    target, _ = dirs(worker)
    assert not target.is_relative_to(worker[0].parents[1])
    assert result["state"] == "prepared"
    assert result["transaction_started"] is False
    assert result["system_snapshot_verified"] is False
    assert result["authorization_to_execute"] is False
    assert scopes == [f"apps-intent:sample-intent:{prepared['receipt_sha256']}:{proof['receipt_sha256']}"]
    assert journal.verify_intent(target, result["intent_sha256"])["plan"] == prepared["plan"]
    with pytest.raises(FileExistsError):
        begin(worker, prepared, proof)
    assert len(live) == 1 and not worker[2].approvals


def test_prior_signature_required(worker, prepared, proof, live):
    with pytest.raises(PermissionError, match="signature evidence required"):
        begin(worker, prepared, proof, attestation_name=None, expected_attestation=None,
              confirm=lambda s: pytest.fail("missing signature"))
    assert not live


def test_wrong_attestation_refused(worker, prepared, proof, live):
    with pytest.raises(PermissionError, match="receipt digest mismatch"):
        begin(worker, prepared, proof, expected_attestation="0"*64,
              confirm=lambda s: pytest.fail("wrong signature"))
    assert not live


def test_intent_refused_before_query(worker, prepared, proof, live):
    with pytest.raises(PermissionError, match="confirmation"):
        begin(worker, prepared, proof, confirm=lambda s: False)
    assert not live and not dirs(worker)[0].exists()


def test_stale_inventory_blocks_intent(worker, prepared, proof, live, monkeypatch):
    monkeypatch.setattr(journal, "_execute_command",
                        lambda *a, **kw: {"exit_code": 0, "log": "fixture 3-1\n"})
    with pytest.raises(PermissionError, match="inventory differs"):
        begin(worker, prepared, proof)
    assert not dirs(worker)[0].exists()


def test_revocation_blocks_intent(worker, prepared, proof, live, monkeypatch):
    def revoke(*a, **kw):
        worker[1].set_stopped(True)
        return {"exit_code": 0, "log": LOCAL}
    monkeypatch.setattr(journal, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        begin(worker, prepared, proof)
    assert not dirs(worker)[0].exists()


@pytest.mark.parametrize("log,status", [(LOCAL, "unchanged"),
    ("glibc 2.42-1\n", "expected-versions"),
    ("glibc 3-1\n", "unexpected-versions")])
def test_observation_is_not_transaction_proof(worker, prepared, proof, live, monkeypatch, log, status):
    intent = begin(worker, prepared, proof)
    target, observation = dirs(worker)
    before = (target / "intent.json").read_bytes()
    monkeypatch.setattr(journal, "_execute_command",
                        lambda *a, **kw: {"exit_code": 0, "log": log})
    result = observe(worker, intent)
    assert result["comparison"]["status"] == status
    assert result["comparison"]["filesystem_verified"] is False
    assert result["transaction_verified"] is False and result["authorization_to_execute"] is False
    assert journal.verify_observation(observation, result["observation_sha256"], target,
                                      intent["intent_sha256"])["comparison"] == result["comparison"]
    assert (target / "intent.json").read_bytes() == before
    with pytest.raises(FileExistsError):
        observe(worker, intent)


def test_observation_denied_without_confirmation(worker, prepared, proof, live):
    intent = begin(worker, prepared, proof)
    with pytest.raises(PermissionError, match="confirmation"):
        observe(worker, intent, confirm=lambda s: False)
    assert len(live) == 1 and not dirs(worker)[1].exists()


@pytest.mark.parametrize("file", ["intent.json", "inventory.txt", "extra"])
def test_tampered_intent_refused(worker, prepared, proof, live, file):
    intent = begin(worker, prepared, proof)
    (dirs(worker)[0] / file).write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        observe(worker, intent, confirm=lambda s: pytest.fail("tampered intent"))
    assert not dirs(worker)[1].exists()


def test_observation_tampering_refused(worker, prepared, proof, live):
    intent = begin(worker, prepared, proof)
    result = observe(worker, intent)
    target, observation = dirs(worker)
    (observation / "inventory.txt").write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        journal.verify_observation(observation, result["observation_sha256"], target,
                                   intent["intent_sha256"])


def test_journal_is_not_copied_into_release_backup(worker, prepared, proof, live):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    intent = begin(worker, prepared, proof)
    root = worker[0]
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, _ = inventory(state)
    restored = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    assert not any("developer-app-journal" in str(p) for p in restored.rglob("*"))
    assert journal.verify_intent(dirs(worker)[0], intent["intent_sha256"])["state"] == "prepared"


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native Pacman journal gate")
def test_native_journal_over_disposable_pacman_database(worker, tmp_path, monkeypatch, signed_fixture):
    database = local_db(tmp_path, monkeypatch)
    entry = database / "local/fixture-1-1"
    (entry / "desc").write_text((entry / "desc").read_text().replace("%NAME%\nfixture\n", "%NAME%\nnewfixture\n"))
    entry.rename(database / "local/newfixture-1-1")
    raw, key, fingerprint, signature = signed_fixture
    monkeypatch.setattr(recovery, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(journal, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(recovery, "cache_input", lambda *a: raw)
    before = {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    plan = planner.plan_apps(worker[0], worker[2], "remove", "newfixture", confirm=lambda s: True)
    record = prepare(worker, plan, prior_filename=FILE, prior_sha=digest(raw))
    proof = sign(worker, record, signature=signature, signature_sha=digest(signature),
                 public_key=key, key_sha=digest(key), fingerprint=fingerprint)
    intent = begin(worker, record, proof)
    result = observe(worker, intent)
    assert result["comparison"]["status"] == "unchanged"
    assert result["transaction_verified"] is False
    assert before == {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    assert not (database / "db.lck").exists()
    print("NATIVE DEVELOPER PACKAGE JOURNAL: PASS", flush=True)


def test_new_install_intent_does_not_require_prior_signature(worker, monkeypatch):
    log = "glibc 2.42-1\n"
    monkeypatch.setattr(recovery, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(journal, "database_source", lambda: (1, 2, 3, 4))
    def execute(*a, **kw):
        return {"exit_code": 0, "log": log}
    monkeypatch.setattr(recovery, "_execute_command", execute)
    monkeypatch.setattr(journal, "_execute_command", execute)
    record = prepare(worker, reviewed("install", None, log=log),
                     prior_filename=None, prior_sha=None)
    result = journal.prepare_intent(worker[0], worker[2], "sample-intent", "sample",
                                    record["receipt_sha256"], confirm=lambda s: True)
    assert result["prior_attestation"] is None
    assert result["prior_attestation_sha256"] is None
    assert result["authorization_to_execute"] is False


def test_journal_capacity_refuses_new_records(worker, prepared, proof, live, monkeypatch):
    monkeypatch.setattr(journal, "MAX_RECORDS", 1)
    intent = begin(worker, prepared, proof)
    with pytest.raises(ValueError, match="capacity exceeded"):
        observe(worker, intent)
    assert not dirs(worker)[1].exists()


def test_revocation_blocks_observation(worker, prepared, proof, live, monkeypatch):
    intent = begin(worker, prepared, proof)
    def revoke(*a, **kw):
        worker[1].set_stopped(True)
        return {"exit_code": 0, "log": LOCAL}
    monkeypatch.setattr(journal, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        observe(worker, intent)
    assert not dirs(worker)[1].exists()
    assert journal.verify_intent(dirs(worker)[0], intent["intent_sha256"])["state"] == "prepared"


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, prepared, proof, live, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(journal.PREPARE_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == journal.PREPARE_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        begin(worker, prepared, proof, confirm=confirm)
    assert not live
    assert not dirs(worker)[0].exists()


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_observe_specific_policy_required(worker, prepared, proof, live, monkeypatch, replacement, phase):
    guardian = worker[2]
    intent = begin(worker, prepared, proof)
    before = len(live)
    target = dirs(worker)[0]
    original = {p.relative_to(target): p.read_bytes() for p in target.rglob("*") if p.is_file()}
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(journal.OBSERVE_ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == journal.OBSERVE_ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        observe(worker, intent, confirm=confirm)
    assert len(live) == before
    assert not dirs(worker)[1].exists()
    assert {p.relative_to(target): p.read_bytes() for p in target.rglob("*") if p.is_file()} == original
