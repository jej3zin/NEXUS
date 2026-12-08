"""Human review evidence from exact real Git objects in disposable profiles."""
import json
import hashlib
import os
import sys

import pytest

from nexus import developer_human_review as human
from nexus.developer import DeveloperStore
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_workspace import draft, review, approved_candidate, git


@pytest.fixture
def candidate(approved_candidate):
    root, owner, _, base, receipt, head = approved_candidate
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}), approval_required=frozenset({human.ACTION})))
    store = DeveloperStore(root/"nexus.db")
    key = store.create("review", "Review exact Git", "Fixture")
    store.change(key, "open", "")
    return root, owner, guardian, store, key, base, receipt, head


def approve(candidate, *, confirm=lambda *a: True, base=None, head=None, receipt=None):
    root, _, guardian, _, key, original, expected, child = candidate
    return human.review_record(root, guardian, key, "candidate", "review-code",
                               base or original, head or child, "edited", receipt or expected,
                               confirm=confirm)


def test_exact_diff_and_historical_approval(candidate):
    root, _, guardian, store, key, base, receipt, head = candidate
    seen = []
    result = approve(candidate, confirm=lambda *args: seen.append(args) or True)
    scope, evidence, patch = seen[0]
    assert b"-print('fixture')" in patch and b"+print('reviewed')" in patch
    assert evidence["diff_sha256"] == hashlib.sha256(patch).hexdigest()
    assert scope == "developer-human-review:" + human.digest(human.canonical(evidence))
    assert result["authorization_to_execute"] is False
    assert result["state"] == "approved"
    assert store.approved_review(key) == {"workspace":"candidate","base_sha":base,"head_sha":head}
    assert any(json.loads(e["event"])["diff_sha256"] == result["diff_sha256"]
               for e in store.history(key) if '"human-review"' in e["event"])
    assert git(root/"workspaces/candidate", "rev-parse", "main").strip().decode() == base
    assert not guardian.approvals
    assert not list(root.parents[3].glob(".developer-human-review-*"))
    with pytest.raises(PermissionError):
        approve(candidate, confirm=lambda *a: pytest.fail("approved record reused"))


def test_refusal_keeps_record_open(candidate):
    _, _, guardian, store, key, *_ = candidate
    with pytest.raises(PermissionError, match="confirmation"):
        approve(candidate, confirm=lambda *a: False)
    assert len(store.history(key)) == 2
    assert not guardian.approvals
    with pytest.raises(PermissionError):
        store.approved_review(key)


@pytest.mark.parametrize("field", ["base","head","receipt"])
def test_wrong_identity_never_confirms(candidate, field):
    value = "f" * (64 if field == "receipt" else 40)
    with pytest.raises((ValueError, PermissionError)):
        approve(candidate, **{field:value}, confirm=lambda *a: pytest.fail("stale identity"))


def test_guardian_revocation_during_review(candidate):
    _, owner, guardian, store, key, *_ = candidate
    def revoke(*args):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        approve(candidate, confirm=revoke)
    assert len(store.history(key)) == 2 and not guardian.approvals


def test_record_changed_even_if_state_returns_to_open(candidate):
    _, _, _, store, key, *_ = candidate
    def change(*args):
        store.change(key, "request_changes", "change")
        store.change(key, "reopen", "")
        return True
    with pytest.raises(PermissionError, match="record changed"):
        approve(candidate, confirm=change)
    with pytest.raises(PermissionError):
        store.approved_review(key)


def test_changed_ref_during_confirmation(candidate):
    root, _, _, store, key, base, *_ = candidate
    def change(*args):
        ref = root/"workspaces/candidate/.git/refs/heads/review-code"
        ref.write_text(base+"\n")
        return True
    with pytest.raises(PermissionError):
        approve(candidate, confirm=change)
    assert len(store.history(key)) == 2


def test_changed_source_during_confirmation(candidate):
    root, _, _, store, key, *_ = candidate
    def change(*args):
        (root/"source-imports/edited/source/main.py").write_bytes(b"tampered\n")
        return True
    with pytest.raises(PermissionError):
        approve(candidate, confirm=change)
    assert len(store.history(key)) == 2


def test_existing_different_binding_refused(candidate):
    _, _, _, store, key, base, _, head = candidate
    store.bind_review(key, "different", base, head)
    with pytest.raises(PermissionError, match="different references"):
        approve(candidate, confirm=lambda *a: pytest.fail("different binding"))


@pytest.mark.parametrize("uid,tty", [(0,True),(1000,False)])
def test_interactive_terminal_required(monkeypatch, uid, tty):
    monkeypatch.setattr(os, "getuid", lambda:uid)
    monkeypatch.setattr(sys.stdin, "isatty", lambda:tty)
    monkeypatch.setattr(sys.stdout, "isatty", lambda:tty)
    with pytest.raises(PermissionError):
        human.confirm("scope", {}, b"diff")


def test_terminal_escapes_untrusted_diff(monkeypatch,capsys):
    monkeypatch.setattr(os, "getuid", lambda:1000)
    monkeypatch.setattr(sys.stdin, "isatty", lambda:True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda:True)
    monkeypatch.setattr("builtins.input",lambda _: "YES")
    assert human.confirm("scope", {}, b"diff\x1b[2J\n")
    output = capsys.readouterr().out
    assert "\x1b" not in output and "\\u001b" in output


def test_invalid_cli_never_opens_profile(monkeypatch):
    monkeypatch.setattr(human,"open_managed_controller",lambda *a:pytest.fail("invalid profile open"))
    assert human.main(["bad","candidate","review-code","a"*40,"b"*40,"edited","c"*64]) == 1


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_review_requires_specific_approval_policy(candidate, monkeypatch, replacement, phase):
    _, _, guardian, store, key, *_ = candidate
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(human.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == human.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda *a: pytest.fail("Review confirmation without approval policy")) if phase == "entry" else (lambda *a: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        approve(candidate, confirm=confirm)
    assert len(store.history(key)) == 2
    with pytest.raises(PermissionError):
        store.approved_review(key)
