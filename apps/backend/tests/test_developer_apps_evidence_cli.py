"""Human CLI evidence inputs, scope separation and native end-to-end handoff."""
import json
import os

import pytest

from nexus import developer_apps_controller as cli
from nexus import developer_app_recovery as recovery
from nexus import developer_app_signature as signed
from nexus import developer_app_journal as journal
from nexus import developer_recovery_signature as attest
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_app_recovery import reviewed
from test_developer_app_signature import signed_fixture, FILE
from test_developer_app_plan import local_db

HASH = "a"*64
FPR = "A"*40


def private_file(directory, name, data):
    path = directory / name
    path.write_bytes(data)
    path.chmod(0o600)
    return str(path)


@pytest.fixture
def inputs(tmp_path):
    directory = tmp_path / "inputs"
    directory.mkdir(mode=0o700)
    signature, key = b"signature", b"public key"
    trust = ["--signature", private_file(directory, "package.sig", signature),
             "--signature-sha", digest(signature),
             "--public-key", private_file(directory, "public.key", key),
             "--key-sha", digest(key), "--fingerprint", FPR]
    plan = reviewed()
    plan_file = private_file(directory, "plan.json", json.dumps(plan).encode())
    return directory, trust, plan_file, plan


@pytest.mark.parametrize("operation", tuple(cli.EVIDENCE))
def test_evidence_commands_dispatch_only_fixed_scoped_action(monkeypatch, capsys, inputs, operation):
    _, trust, plan_file, plan = inputs
    root, guardian = object(), object()
    calls = []
    def opening(actions):
        assert actions == {cli.EVIDENCE[operation]}
        calls.append("open")
        return root, guardian
    monkeypatch.setattr(cli, "open_managed_controller", opening)
    trust_kwargs = {"signature": b"signature", "signature_sha": digest(b"signature"),
                    "public_key": b"public key", "key_sha": digest(b"public key"),
                    "fingerprint": FPR}
    cases = {
        "preview-signed": (signed, "plan_signed_install", [FILE, HASH, *trust],
                           (FILE, HASH), trust_kwargs),
        "prepare-recovery": (recovery, "prepare_recovery",
            ["record", plan_file, plan["plan_sha256"], "--prior-filename", FILE, "--prior-sha", HASH],
            ("record", plan, plan["plan_sha256"]), {"prior_filename": FILE, "prior_sha": HASH}),
        "attest-prior": (attest, "attest_prior", ["record", HASH, "proof", *trust],
                        ("record", HASH, "proof"), trust_kwargs),
        "prepare-intent": (journal, "prepare_intent",
            ["intent", "record", HASH, "--attestation", "proof", "--attestation-sha", HASH],
            ("intent", "record", HASH), {"attestation_name": "proof", "expected_attestation": HASH}),
        "observe-intent": (journal, "observe_intent", ["intent", HASH], ("intent", HASH), {}),
    }
    module, method, argv, positional, keywords = cases[operation]
    def run(*args, **kwargs):
        assert args == (root, guardian, *positional)
        assert kwargs == {**keywords, "confirm": cli.confirm}
        calls.append("run")
        return {"authorization_to_execute": False}
    monkeypatch.setattr(module, method, run)
    assert cli.main([operation, *argv]) == 0
    assert calls == ["open", "run"]
    assert json.loads(capsys.readouterr().out)["authorization_to_execute"] is False


@pytest.mark.parametrize("case", ["relative", "symlink", "hardlink", "public", "empty", "oversize", "digest"])
def test_local_input_rejects_unsafe_or_unverified_files(inputs, case):
    directory, _, _, _ = inputs
    path = private_file(directory, "data", b"data")
    maximum, expected = 16, digest(b"data")
    if case == "relative":
        path = "data"
    elif case == "symlink":
        (directory / "link").symlink_to(path)
        path = str(directory / "link")
    elif case == "hardlink":
        os.link(path, directory / "link")
    elif case == "public":
        (directory / "data").chmod(0o644)
    elif case == "empty":
        (directory / "data").write_bytes(b"")
    elif case == "oversize":
        maximum = 2
    else:
        expected = HASH
    with pytest.raises((ValueError, OSError)):
        cli.local_input(path, maximum, expected)


@pytest.mark.parametrize("argv", [
    ["observe-intent", "../bad", HASH],
    ["observe-intent", "record", "bad"],
    ["preview-signed", FILE, HASH],
    ["prepare-intent", "intent", "record", HASH, "--force"],
])
def test_invalid_evidence_cli_arguments_never_open_state(monkeypatch, argv):
    monkeypatch.setattr(cli, "open_managed_controller",
                        lambda *a: pytest.fail("invalid command opened state"))
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2


@pytest.mark.parametrize("operation", ["prepare-recovery", "prepare-intent"])
def test_incomplete_optional_pair_refused(monkeypatch, capsys, inputs, operation):
    _, _, plan_file, plan = inputs
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: (None, None))
    monkeypatch.setattr(recovery, "prepare_recovery", lambda *a, **kw: pytest.fail("incomplete identity"))
    monkeypatch.setattr(journal, "prepare_intent", lambda *a, **kw: pytest.fail("incomplete identity"))
    argv = (["record", plan_file, plan["plan_sha256"], "--prior-filename", FILE]
            if operation == "prepare-recovery" else ["intent", "record", HASH, "--attestation", "proof"])
    assert cli.main([operation, *argv]) == 1
    assert json.loads(capsys.readouterr().err)["authorization_to_execute"] is False


def test_bad_plan_digest_never_dispatches(monkeypatch, capsys, inputs):
    _, _, plan_file, _ = inputs
    monkeypatch.setattr(cli, "open_managed_controller", lambda *a: (None, None))
    monkeypatch.setattr(recovery, "prepare_recovery", lambda *a, **kw: pytest.fail("bad digest"))
    assert cli.main(["prepare-recovery", "record", plan_file, HASH]) == 1
    assert json.loads(capsys.readouterr().err)["authorization_to_execute"] is False


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit native evidence controller handoff")
def test_native_cli_evidence_handoff(profile, tmp_path, monkeypatch, capsys, signed_fixture):
    root, _, owner, _ = profile
    database = local_db(tmp_path, monkeypatch)
    entry = database / "local/fixture-1-1"
    (entry / "desc").write_text((entry / "desc").read_text().replace("%NAME%\nfixture\n", "%NAME%\nnewfixture\n"))
    entry.rename(database / "local/newfixture-1-1")
    raw, key, fingerprint, signature = signed_fixture
    monkeypatch.setattr(recovery, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(journal, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(recovery, "cache_input", lambda *a: raw)
    monkeypatch.setattr(cli, "open_managed_controller", lambda actions: (root, open_guardian(
        owner.path.parent, Policy(allowed=frozenset({"developer.execute"}),
                                  approval_required=frozenset(actions)))))
    monkeypatch.setattr(cli, "confirm", lambda scope: True)
    directory = tmp_path / "cli-inputs"
    directory.mkdir(mode=0o700)
    trust = ["--signature", private_file(directory, "package.sig", signature),
             "--signature-sha", digest(signature), "--public-key", private_file(directory, "public.key", key),
             "--key-sha", digest(key), "--fingerprint", fingerprint]
    before = {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    def call(*argv):
        assert cli.main(list(argv)) == 0
        result = json.loads(capsys.readouterr().out)
        assert result.get("authorization_to_execute", False) is False
        return result
    plan = call("preview-remove", "newfixture")
    filename = private_file(directory, "plan.json", json.dumps(plan).encode())
    record = call("prepare-recovery", "record", filename, plan["plan_sha256"],
                  "--prior-filename", FILE, "--prior-sha", digest(raw))
    proof = call("attest-prior", "record", record["receipt_sha256"], "proof", *trust)
    intent = call("prepare-intent", "intent", "record", record["receipt_sha256"],
                  "--attestation", "proof", "--attestation-sha", proof["receipt_sha256"])
    observation = call("observe-intent", "intent", intent["intent_sha256"])
    assert observation["comparison"]["status"] == "unchanged"
    assert observation["transaction_verified"] is False
    assert before == {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    assert not (database / "db.lck").exists()
    print("NATIVE DEVELOPER CLI EVIDENCE HANDOFF: PASS", flush=True)
