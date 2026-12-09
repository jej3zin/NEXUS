from contextlib import contextmanager
from threading import RLock
import sqlite3

import pytest
from fastapi.testclient import TestClient

from nexus import knowledge_scheduler as scheduler_module
from nexus.guardian import Decision
from nexus.knowledge_scheduler import KnowledgeReviewScheduler, INTERVAL_SECONDS
from nexus.main import app


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 1
        self.stopped = False
        self.policy = self
        self.denied = set()

    def status(self):
        return {"stopped": self.stopped}

    def evaluate(self, action):
        return Decision.DENY if action in self.denied else Decision.ALLOW

    def require(self, action):
        if self.stopped or self.evaluate(action) != Decision.ALLOW:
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
        self.calls = 0
        self.callback = lambda: None

    def knowledge_review_plan(self, *, limit):
        assert limit == 50
        self.calls += 1
        self.callback()
        return {"items": [{"review_status": "review_due"}, {"review_status": "unknown"},
                          {"review_status": "recently_reviewed"}],
                "metadata_conflicts_on_page": [{}], "next_offset": 50,
                "generated_at": "2026-12-09T12:00:00+00:00"}


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setattr(scheduler_module, "background_busy", lambda: False)
    time = [0]
    store, guardian = Store(), Guardian()
    review = KnowledgeReviewScheduler(store, guardian, clock=lambda: time[0])
    yield review, store, guardian, time
    review.close()


def test_explicit_session_and_six_hour_cadence(setup):
    review, store, guardian, time = setup
    review.tick()
    assert store.calls == 0
    with pytest.raises(PermissionError):
        review.start(False)
    assert review.start(True)["active"]
    review.tick()
    assert store.calls == 1
    report = review.status()["report"]
    assert report == {"status": "ok", "checked": 3, "review_due": 1, "unknown_date": 1,
                      "metadata_conflicts": 1, "partial": True,
                      "generated_at": "2026-12-09T12:00:00+00:00"}
    time[0] = INTERVAL_SECONDS - 1
    review.start(True)
    review.tick()
    assert store.calls == 1
    time[0] = INTERVAL_SECONDS
    review.tick()
    assert store.calls == 2
    assert not review.pause()["active"]
    assert review.status()["report"] is None


def test_generation_busy_defers_without_consuming_cadence(setup, monkeypatch):
    review, store, _, _ = setup
    review.start(True)
    monkeypatch.setattr(scheduler_module, "background_busy", lambda: True)
    review.tick()
    assert store.calls == 0
    monkeypatch.setattr(scheduler_module, "background_busy", lambda: False)
    review.tick()
    assert store.calls == 1


def test_revocation_during_collection_discards_report(setup):
    review, store, guardian, _ = setup
    review.start(True)
    store.callback = lambda: setattr(guardian, "epoch", 2)
    review.tick()
    assert not review.status()["active"]
    assert review.status()["report"] is None
    review.tick()
    assert store.calls == 1


def test_pause_during_collection_discards_report(setup):
    review, store, _, _ = setup
    review.start(True)
    store.callback = review.pause
    review.tick()
    assert review.status()["report"] is None


def test_failure_does_not_publish_stale_success(setup):
    review, store, _, time = setup
    review.start(True)
    review.tick()
    time[0] = INTERVAL_SECONDS
    def fail():
        raise sqlite3.OperationalError("busy")
    store.callback = fail
    review.tick()
    assert review.status()["report"] == {"status": "unavailable"}


def test_private_mode_unavailable(setup):
    _, store, guardian, _ = setup
    review = KnowledgeReviewScheduler(store, guardian, enabled=False)
    with pytest.raises(PermissionError):
        review.start(True)
    assert not review.status()["available"]
    review.close()


@pytest.mark.parametrize("mode", ["offline", "private"])
def test_schedule_api_auth_and_session_boundary(tmp_path, monkeypatch, mode):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", mode)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        url = "/api/v1/learning/knowledge/schedule"
        assert api.get(url).status_code == 401
        api.headers["Authorization"] = "Bearer " + app.state.token
        assert api.get(url).json()["active"] is False
        assert api.post(url+"/start", json={"confirmed": "true"}).status_code == 422
        assert api.post(url+"/start", json={"confirmed": False}).status_code == 403
        result = api.post(url+"/start", json={"confirmed": True})
        assert result.status_code == (200 if mode == "offline" else 403)
        if mode == "offline":
            assert result.json()["active"] is True
            assert api.post(url+"/pause").json()["active"] is False
            assert api.get(url).json()["report"] is None


def test_denied_read_permission_pauses_before_collection(setup):
    review, store, guardian, _ = setup
    review.start(True)
    guardian.denied.add("memory.read")
    review.tick()
    assert not review.status()["active"]
    assert store.calls == 0
