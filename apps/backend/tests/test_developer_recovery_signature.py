"""Prior package signature evidence: exact bytes, fresh trust and recovery."""
import os
from pathlib import Path

import pytest

from nexus import developer_recovery_signature as attest
from nexus import developer_app_recovery as recovery
from nexus import developer_app_plan as planner
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_app_recovery import query, invoke as prepare, RAW
from test_developer_app_signature import signed_fixture, KEY, SIG, FPR, LISTING, VALID, FILE
from test_developer_app_plan import local_db


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({attest.ACTION, recovery.ACTION, planner.ACTION})))
    return root, owner, guardian


@pytest.fixture
def prepared(worker, query):
    return prepare(worker)


@pytest.fixture
def verifier(worker, prepared, monkeypatch):
    calls = []
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert not artifact and "--unshare-all" in command and "--clearenv" in command
        assert "/usr/bin/gpg" in command and "--no-auto-key-retrieve" in command
        if "--verify" in command:
            stage = Path(command[command.index("/workspace") - 1])
            assert (stage / "prior-package").read_bytes() == RAW
            assert (stage / "prior-package.sig").read_bytes() == SIG
            return {"exit_code": 0, "log": VALID}
        if "--dry-run" in command or "--list-keys" in command:
            return {"exit_code": 0, "log": LISTING}
        return {"exit_code": 0, "log": ""}
    monkeypatch.setattr(attest, "_execute_command", execute)
    return calls


def invoke(worker, prepared, *, confirm=lambda scope: True, expected=None, **overrides):
    kwargs = {"signature": SIG, "signature_sha": digest(SIG),
              "public_key": KEY, "key_sha": digest(KEY), "fingerprint": FPR}
    kwargs.update(overrides)
    return attest.attest_prior(worker[0], worker[2], "sample",
        expected or prepared["receipt_sha256"], "verified", confirm=confirm, **kwargs)


def directories(worker):
    root = worker[0]
    return root / "developer-app-signatures/verified", root / "developer-app-recovery/sample"


def test_attestation_binds_prior_package_and_preserves_original(worker, prepared, verifier):
    target, original = directories(worker)
    before = {p.name: p.read_bytes() for p in original.iterdir()}
    scopes = []
    result = invoke(worker, prepared, confirm=lambda scope: scopes.append(scope) or True)
    assert result["signature_verified"] is True
    assert result["authorization_to_execute"] is False and result["rollback_verified"] is False
    assert result["package_sha256"] == digest(RAW)
    assert result["signer_fingerprint"] == FPR
    assert scopes == [f"apps-recovery-signature:sample:{prepared['receipt_sha256']}:{digest(RAW)}:{digest(SIG)}:{digest(KEY)}:{FPR}:verified"]
    assert len(verifier) == 5 and not worker[2].approvals
    assert attest.verify_attestation(target, result["receipt_sha256"], original,
                                     prepared["receipt_sha256"])["package_sha256"] == digest(RAW)
    assert before == {p.name: p.read_bytes() for p in original.iterdir()}
    with pytest.raises(FileExistsError):
        invoke(worker, prepared)


def test_refusal_never_launches_verifier(worker, prepared, verifier):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, prepared, confirm=lambda scope: False)
    assert not verifier and not directories(worker)[0].exists()


@pytest.mark.parametrize("case", ["receipt", "signature", "key", "prior"])
def test_invalid_inputs_never_confirm(worker, prepared, verifier, case):
    kwargs = {}
    if case == "receipt":
        kwargs["expected"] = "0"*64
    elif case == "signature":
        kwargs["signature"] = b"changed"
    elif case == "key":
        kwargs["public_key"] = b"changed"
    else:
        (directories(worker)[1] / "prior-package").write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        invoke(worker, prepared, confirm=lambda scope: pytest.fail("invalid evidence"), **kwargs)
    assert not verifier


def test_wrong_signer_never_publishes(worker, prepared, verifier, monkeypatch):
    real = attest._execute_command
    def wrong(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "--verify" in command:
            result["log"] = VALID.replace(FPR, "B"*40)
        return result
    monkeypatch.setattr(attest, "_execute_command", wrong)
    with pytest.raises(PermissionError):
        invoke(worker, prepared)
    assert not directories(worker)[0].exists()


def test_revocation_during_verification_never_publishes(worker, prepared, verifier, monkeypatch):
    real = attest._execute_command
    def revoke(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "--verify" in command:
            worker[1].set_stopped(True)
        return result
    monkeypatch.setattr(attest, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(worker, prepared)
    assert not directories(worker)[0].exists()


@pytest.mark.parametrize("file", ["public.key", "package.sig", "receipt.json", "extra"])
def test_attestation_tampering_rejected(worker, prepared, verifier, file):
    result = invoke(worker, prepared)
    target, original = directories(worker)
    (target / file).write_bytes(b"changed")
    with pytest.raises((ValueError, PermissionError)):
        attest.verify_attestation(target, result["receipt_sha256"], original, prepared["receipt_sha256"])


def test_attestation_survives_backup(worker, prepared, verifier):
    from nexus.local_update_policy import Candidate
    from nexus.local_update_state import inventory, prepare_state
    result = invoke(worker, prepared)
    root = worker[0]
    state, manager = root.parents[1], root.parents[3]
    candidate = Candidate(state.name, "b"*40)
    (manager / "releases" / candidate.head_sha).mkdir(mode=0o700)
    files, dirs = inventory(state)
    restored = prepare_state(manager, candidate, config_paths=tuple(sorted(files)))["state"]
    target, original = directories(worker)
    assert attest.verify_attestation(restored / target.relative_to(state), result["receipt_sha256"],
        restored / original.relative_to(state), prepared["receipt_sha256"])["signature_verified"] is True
    assert inventory(restored) == (files, dirs)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit real prior package signature gate")
@pytest.mark.parametrize("case", ["valid", "wrong-key", "bad-signature"])
def test_native_prior_signature(worker, tmp_path, monkeypatch, signed_fixture, case):
    database = local_db(tmp_path, monkeypatch)
    entry = database / "local/fixture-1-1"
    (entry / "desc").write_text((entry / "desc").read_text().replace("%NAME%\nfixture\n", "%NAME%\nnewfixture\n"))
    entry.rename(database / "local/newfixture-1-1")
    raw, key, fingerprint, signature = signed_fixture
    monkeypatch.setattr(recovery, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(recovery, "cache_input", lambda *a: raw)
    plan = planner.plan_apps(worker[0], worker[2], "remove", "newfixture", confirm=lambda scope: True)
    prepared = prepare(worker, plan, prior_filename=FILE, prior_sha=digest(raw))
    if case == "wrong-key":
        fingerprint = "0"*40
    elif case == "bad-signature":
        signature = b"invalid signature"
    before = {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    def call():
        return invoke(worker, prepared, signature=signature, signature_sha=digest(signature),
                      public_key=key, key_sha=digest(key), fingerprint=fingerprint)
    if case == "valid":
        result = call()
        target, original = directories(worker)
        assert attest.verify_attestation(target, result["receipt_sha256"], original,
            prepared["receipt_sha256"])["signature_verified"] is True
    else:
        with pytest.raises((PermissionError, ValueError)):
            call()
        assert not directories(worker)[0].exists()
    assert before == {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    assert not list(worker[0].parents[3].glob(".developer-recovery-signature-*"))
    print(f"NATIVE DEVELOPER PRIOR SIGNATURE {case.upper()}: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, prepared, verifier, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(attest.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == attest.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, prepared, confirm=confirm)
    assert not verifier
    assert not directories(worker)[0].exists()
