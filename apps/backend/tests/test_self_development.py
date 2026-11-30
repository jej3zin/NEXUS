import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from nexus.self_development import CHECKS, ReviewLedger

PATH = "docs/example.md"
BASE = "a" * 40
CANDIDATE = "b" * 40


@pytest.fixture
def ledger(tmp_path):
    return ReviewLedger(tmp_path / "review.db", allowed_paths=frozenset({PATH}))


def submit(ledger, **overrides):
    data = dict(objective="Correct documented example", rationale="Regression report",
                risk="low", base_sha=BASE, candidate_sha=CANDIDATE,
                paths=[PATH], provenance="Human-maintained synthetic repository")
    return ledger.submit(**(data | overrides))


def review(ledger, proposal, **overrides):
    data = dict(expected_digest=proposal["digest"], candidate_sha=CANDIDATE,
                decision="reviewed", reviewer="maintainer", notes="Manual inspection",
                evidence={check: {"passed": True, "sha256": "c" * 64} for check in CHECKS})
    return ledger.record_review(proposal["id"], **(data | overrides))


def test_review_persists_and_is_terminal(ledger):
    proposal = submit(ledger)
    assert proposal["state"] == "pending"
    assert review(ledger, proposal)["state"] == "reviewed"
    reopened = ReviewLedger(ledger.database, allowed_paths=frozenset({PATH}))
    assert reopened.get(proposal["id"])["state"] == "reviewed"
    assert [e["event"] for e in reopened.events(proposal["id"])] == ["submitted", "reviewed"]
    with pytest.raises(ValueError, match="Terminal"):
        review(reopened, proposal)


@pytest.mark.parametrize("path", ["../secret", "/etc/passwd", "docs/../secret",
                                  "docs\\example.md", ".git/config", "docs//example.md"])
def test_invalid_paths(ledger, path):
    with pytest.raises(ValueError):
        submit(ledger, paths=[path])


@pytest.mark.parametrize("path", ["apps/backend/nexus/guardian.py", "docs/other.md"])
def test_denied_paths(ledger, path):
    with pytest.raises(PermissionError):
        submit(ledger, paths=[path])


def test_empty_scope_and_revocation(ledger):
    proposal = submit(ledger)
    revoked = ReviewLedger(ledger.database, allowed_paths=frozenset())
    with pytest.raises(PermissionError):
        submit(revoked)
    with pytest.raises(PermissionError):
        review(revoked, proposal)
    assert revoked.get(proposal["id"])["state"] == "pending"
    assert review(revoked, proposal, decision="cancelled", evidence=None)["state"] == "cancelled"


@pytest.mark.parametrize("overrides", [
    {"candidate_sha": "bad"}, {"base_sha": CANDIDATE},
    {"paths": []}, {"paths": [PATH, PATH]}, {"risk": "unknown"}, {"objective": " "},
])
def test_invalid_proposals(ledger, overrides):
    with pytest.raises(ValueError):
        submit(ledger, **overrides)


@pytest.mark.parametrize("overrides", [
    {"expected_digest": "0" * 64}, {"candidate_sha": "d" * 40},
    {"evidence": {}}, {"evidence": None},
    {"evidence": {c: {"passed": False, "sha256": "c" * 64} for c in CHECKS}},
    {"evidence": {c: {"passed": 1, "sha256": "c" * 64} for c in CHECKS}},
    {"evidence": {c: {"passed": True, "sha256": "c" * 40} for c in CHECKS}},
    {"decision": "approved"},
])
def test_review_fails_closed(ledger, overrides):
    proposal = submit(ledger)
    with pytest.raises(ValueError):
        review(ledger, proposal, **overrides)
    assert ledger.get(proposal["id"])["state"] == "pending"
    assert len(ledger.events(proposal["id"])) == 1


def test_payload_tampering_detected(ledger):
    proposal = submit(ledger)
    with sqlite3.connect(ledger.database) as db:
        db.execute("UPDATE selfdev_proposals SET payload='{}' WHERE id=?", (proposal["id"],))
    with pytest.raises(ValueError, match="integrity"):
        ledger.get(proposal["id"])


def test_concurrent_review_only_one_transition(ledger):
    proposal = submit(ledger)

    def attempt():
        try:
            review(ledger, proposal)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [False, True]
    assert len(ledger.events(proposal["id"])) == 2


def test_rejection(ledger):
    proposal = submit(ledger)
    assert review(ledger, proposal, decision="rejected", evidence=None)["state"] == "rejected"
    with pytest.raises(ValueError):
        review(ledger, proposal)
