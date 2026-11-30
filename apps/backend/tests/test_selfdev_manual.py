from hashlib import sha256
import sys

import pytest

from nexus.guardian import Policy, RuntimeGuardian
from nexus.self_development import CHECKS, ReviewLedger
from nexus.selfdev_evidence import REVIEW_ACTION
from nexus.selfdev_manual import ACTION, review_interactively


@pytest.fixture
def case(tmp_path, monkeypatch):
    guardian = RuntimeGuardian(tmp_path / "guardian.db", Policy(allowed=frozenset({
        ACTION, REVIEW_ACTION, "guardian.stop",
    })))
    ledger = ReviewLedger(tmp_path / "review.db", allowed_paths=frozenset({"docs/example.md"}))
    proposal = ledger.submit(objective="Example", rationale="Maintenance", risk="low",
                             base_sha="a" * 40, candidate_sha="b" * 40,
                             paths=["docs/example.md"], provenance="Synthetic fixture")
    artifacts = {name: name.encode() for name in CHECKS}
    manifest = {"proposal_digest": proposal["digest"], "candidate_sha": "b" * 40,
                "checks": {name: {"passed": True, "sha256": sha256(data).hexdigest()}
                           for name, data in artifacts.items()}}
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    return guardian, ledger, proposal, manifest, artifacts


def run(case):
    guardian, ledger, proposal, manifest, artifacts = case
    return review_interactively(guardian, ledger, proposal["id"], reviewer="maintainer",
                                manifest=manifest, artifacts=artifacts)


def respond(monkeypatch, *answers):
    responses = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(responses))


def confirm(proposal, decision):
    return f"{decision} {'b' * 40} {proposal['digest']}"


@pytest.mark.parametrize("decision", ["reviewed", "rejected", "cancelled"])
def test_records_manual_decision(case, monkeypatch, decision):
    respond(monkeypatch, decision, "Checked", confirm(case[2], decision))
    assert run(case)["state"] == decision
    assert len(case[1].events(case[2]["id"])) == 2


@pytest.mark.parametrize("answers", [("abort",), ("rejected", "Checked", "wrong")])
def test_abort_leaves_pending(case, monkeypatch, answers):
    respond(monkeypatch, *answers)
    assert run(case) is None
    assert case[1].get(case[2]["id"])["state"] == "pending"


def test_noninteractive_denied(case, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(PermissionError, match="terminal"):
        run(case)


def test_tampered_evidence_denied(case, monkeypatch):
    case[4]["unit"] = b"tampered"
    respond(monkeypatch, "reviewed")
    with pytest.raises(ValueError, match="Evidence"):
        run(case)
    assert case[1].get(case[2]["id"])["state"] == "pending"


def test_stop_during_confirmation(case, monkeypatch):
    responses = iter(["rejected", "Checked"])
    def answer(prompt):
        if prompt == "Confirmation: ":
            case[0].set_stopped(True)
            return confirm(case[2], "rejected")
        return next(responses)
    monkeypatch.setattr("builtins.input", answer)
    with pytest.raises(PermissionError):
        run(case)
    assert case[1].get(case[2]["id"])["state"] == "pending"


def test_denied_by_default(case, tmp_path):
    guardian = RuntimeGuardian(tmp_path / "denied.db", Policy())
    with pytest.raises(PermissionError):
        run((guardian, *case[1:]))
