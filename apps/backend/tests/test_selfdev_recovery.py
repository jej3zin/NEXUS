from hashlib import sha256
import json
import sqlite3

import pytest

from nexus.self_development import CHECKS, ReviewLedger
from nexus.selfdev_recovery import inspect_history


class Guardian:
    allowed = True

    def require(self, action):
        assert action == "selfdev.backup.inspect"
        if not self.allowed:
            raise PermissionError(action)


@pytest.fixture
def case(tmp_path):
    ledger = ReviewLedger(tmp_path / "review.db", allowed_paths=frozenset({"example.py"}))
    p = ledger.submit(objective="Example", rationale="Review", risk="low", base_sha="a" * 40,
                      candidate_sha="b" * 40, paths=["example.py"], provenance="Local fixture")
    return Guardian(), ledger, p


def inspect(case):
    guardian, ledger, _ = case
    with sqlite3.connect(ledger.database) as db:
        data = db.serialize()
    return inspect_history(guardian, data, sha256(data).hexdigest())


def review(case, state):
    _, ledger, p = case
    evidence = {key: {"passed": True, "sha256": "c" * 64} for key in CHECKS} if state == "reviewed" else None
    ledger.record_review(p["id"], expected_digest=p["digest"], candidate_sha="b" * 40,
                         decision=state, reviewer="Maintainer", notes="Manual", evidence=evidence)


@pytest.mark.parametrize("state", ["pending", "reviewed", "rejected", "cancelled"])
def test_valid_history(case, state):
    if state != "pending":
        review(case, state)
    result = inspect(case)
    assert result["history_consistent"] is True
    assert not result["origin_authenticated"] and not result["live_database_changed"]
    assert result["counts"]["selfdev_events"] == (1 if state == "pending" else 2)


@pytest.mark.parametrize("sql", [
    "UPDATE selfdev_proposals SET payload='{}'",
    "UPDATE selfdev_proposals SET state='reviewed'",
    "DELETE FROM selfdev_events",
    "UPDATE selfdev_events SET details='{}'",
    "INSERT INTO selfdev_events(proposal_id,timestamp,event,details) SELECT proposal_id,timestamp,event,details FROM selfdev_events",
])
def test_inconsistent_history(case, sql):
    with sqlite3.connect(case[1].database) as db:
        db.execute(sql)
    with pytest.raises(ValueError):
        inspect(case)


def test_candidate_mismatch(case):
    review(case, "reviewed")
    with sqlite3.connect(case[1].database) as db:
        details = json.loads(db.execute("SELECT details FROM selfdev_events WHERE event='reviewed'").fetchone()[0])
        details["candidate_sha"] = "d" * 40
        db.execute("UPDATE selfdev_events SET details=? WHERE event='reviewed'", (json.dumps(details),))
    with pytest.raises(ValueError, match="candidate mismatch"):
        inspect(case)


def test_denied(case):
    case[0].allowed = False
    with pytest.raises(PermissionError):
        inspect(case)
