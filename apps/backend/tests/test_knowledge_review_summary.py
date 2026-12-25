from contextlib import contextmanager
from threading import RLock
import sqlite3

import pytest
from nexus import knowledge_scheduler as s, knowledge_review_summary as summary, knowledge_import_review as imports
from nexus.guardian import Decision


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.policy = self
        self.denied = False

    def status(self):
        return {"stopped": False}

    def evaluate(self, action):
        return Decision.DENY if self.denied else Decision.ALLOW

    def require(self, action):
        if self.denied:
            raise PermissionError(action)

    @contextmanager
    def authorized_publication(self, epoch, actions):
        with self.lock:
            if epoch != self.epoch:
                raise PermissionError("revoked")
            for action in actions:
                self.require(action)
            yield


class Store:
    def __init__(self):
        self.calls = []
        self.more = True

    def knowledge_review_plan(self, *, limit, after_id):
        self.calls.append(after_id)
        return {"items": [{"review_status": "review_due"}], "metadata_conflicts_on_page": [],
                "next_cursor": "next" if self.more and not after_id else None, "generated_at": "fixture"}


@pytest.fixture
def setup(monkeypatch):
    time = [0]
    store, g, calls = Store(), Guardian(), []
    def audit(store):
        calls.append(store)
        return {"status": "ok", "scanned": 56}
    monkeypatch.setattr(s, "background_busy", lambda: False)
    review = s.KnowledgeReviewScheduler(store, g, clock=lambda: time[0], import_audit=audit)
    yield review, store, g, time, calls
    review.close()


def pending(setup):
    review, store, g, time, calls = setup
    review.start(True)
    review.tick()
    time[0] += s.BATCH_DELAY_SECONDS
    review.tick()
    assert review.status()["report"]["import_review"] == {"status": "pending"}
    time[0] += s.BATCH_DELAY_SECONDS


def test_audit_after_pages_and_cadence(setup):
    review, store, g, time, calls = setup
    review.tick()
    assert not calls and not store.calls
    pending(setup)
    assert store.calls == ["", "next"] and not calls
    review.tick()
    report = review.status()["report"]
    assert report["checked"] == 2 and report["import_review"]["scanned"] == 56
    assert calls == [store]
    time[0] += s.INTERVAL_SECONDS - 1
    review.tick()
    assert store.calls == ["", "next"]
    time[0] += 1
    review.tick()
    assert store.calls[-1] == ""


def test_busy_defers_pending_phase(setup, monkeypatch):
    pending(setup)
    review, store, g, time, calls = setup
    monkeypatch.setattr(s, "background_busy", lambda: True)
    review.tick()
    assert not calls
    monkeypatch.setattr(s, "background_busy", lambda: False)
    review.tick()
    assert calls == [store]


@pytest.mark.parametrize("change", ["epoch", "policy", "pause"])
def test_revoked_or_paused_during_audit(setup, change):
    pending(setup)
    review, store, g, time, calls = setup
    def audit(store):
        if change == "epoch":
            g.epoch += 1
        elif change == "policy":
            g.denied = True
        else:
            review.pause()
        return {"status": "ok", "scanned": 56}
    review.import_audit = audit
    review.tick()
    assert review.status()["report"] is None
    assert not review.status()["active"]


def test_audit_error_retains_general_review(setup):
    pending(setup)
    review, store, g, time, calls = setup
    def fail(store):
        raise sqlite3.OperationalError("busy")
    review.import_audit = fail
    review.tick()
    report = review.status()["report"]
    assert report["checked"] == 2
    assert report["import_review"] == {"status": "unavailable"}


def test_summary_strips_details(monkeypatch):
    def audit(store, *, limit):
        assert limit == 1
        return {"scanned": 56, "structured": 56, "generic": 0, "priority_count": 2,
                "variant_group_count": 1, "snapshot_limit": 2000, "reason_counts": {"review_due": 2},
                "priorities": [{"id": "secret"}], "variant_groups": [{"id": "secret"}]}
    monkeypatch.setattr(imports, "audit", audit)
    result = summary.summarize(None)
    assert result["status"] == "ok" and result["priority_count"] == 2
    assert "secret" not in str(result)


@pytest.mark.parametrize("error,status", [(imports.SnapshotLimitError, "limit_exceeded"),
    (sqlite3.OperationalError, "unavailable"), (TimeoutError, "unavailable")])
def test_summary_errors(monkeypatch, error, status):
    def fail(*args, **kwargs):
        raise error("private detail")
    monkeypatch.setattr(imports, "audit", fail)
    assert summary.summarize(None) == {"status": status}
