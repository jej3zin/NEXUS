"""Metadata-only writes: actual SQLite transactions and independent Guardian."""
from contextlib import closing
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from nexus import developer_api
from nexus.agent_controls import AgentControls
from nexus.developer import DeveloperStore
from nexus.developer_access import READ_ACTION, RECORD_ACTION, managed_operation
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.main import app
from test_developer_access import profile

TOKEN = "a"*64
HEADERS = {"Authorization": "Bearer " + TOKEN}
PREFIX = "/api/v1/developer"
DRAFT = {"kind": "review", "title": "Review fixture", "body": "Local discussion"}


@pytest.fixture
def api(profile, monkeypatch):
    root, manager, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({READ_ACTION, RECORD_ACTION})))
    monkeypatch.setattr(app.state, "db", root / "nexus.db", raising=False)
    monkeypatch.setattr(app.state, "core", SimpleNamespace(guardian=guardian), raising=False)
    monkeypatch.setattr(app.state, "token", TOKEN, raising=False)
    return TestClient(app, base_url="http://localhost"), root, manager, owner, guardian


def post(api, path, body, headers=HEADERS):
    return api[0].post(PREFIX + path, json=body, headers=headers)


def create(api):
    response = post(api, "/records", DRAFT)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["authorization_to_execute"] is False
    return response.json()["id"]


def change(api, key, action, expected_state, note=""):
    return post(api, f"/records/{key}/change",
                {"action": action, "expected_state": expected_state, "note": note})


def counts(api):
    with closing(sqlite3.connect(api[1] / "nexus.db")) as db:
        return tuple(db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
                     for table in ("developer_records", "developer_events", "developer_review_refs"))


def test_metadata_lifecycle_and_history(api):
    key = create(api)
    for action, before, after, note in (
        ("open", "draft", "open", ""),
        ("comment", "open", "open", "Review this change"),
        ("request_changes", "open", "changes_requested", "Correction needed"),
        ("reopen", "changes_requested", "open", ""),
    ):
        response = change(api, key, action, before, note)
        assert response.status_code == 200
        assert response.json() == {"id": key, "state": after, "authorization_to_execute": False}
    listing = api[0].get(PREFIX + "/records", headers=HEADERS).json()
    assert listing["items"][0]["state"] == "open"
    assert listing["items"][0]["base_sha"] is None
    history = api[0].get(PREFIX + f"/records/{key}/history", headers=HEADERS).json()
    assert len(history["items"]) == 5
    assert counts(api) == (1, 5, 0)
    assert not api[4].approvals


@pytest.mark.parametrize("body", [
    {**DRAFT, "confirmed": True}, {**DRAFT, "state": "approved"},
    {**DRAFT, "kind": "unknown"}, {**DRAFT, "title": ""},
    {**DRAFT, "title": "x"*201}, {**DRAFT, "body": "x"*16001},
    {**DRAFT, "body": 3},
])
def test_invalid_create_never_writes(api, body):
    assert post(api, "/records", body).status_code == 422
    assert counts(api) == (0, 0, 0)


@pytest.mark.parametrize("action", ["approve", "close", "merge", "bind", "execute", "release"])
def test_sensitive_transitions_have_no_http_authority(api, action):
    key = create(api)
    assert change(api, key, "open", "draft").status_code == 200
    before = counts(api)
    assert change(api, key, action, "open").status_code == 422
    assert counts(api) == before
    assert not api[4].approvals


def test_confirmation_field_cannot_enable_approval(api):
    key = create(api)
    assert post(api, f"/records/{key}/change", {"action": "approve", "expected_state": "open",
               "note": "", "confirmed": True}).status_code == 422
    assert counts(api) == (1, 1, 0)


def test_stale_or_invalid_transition_is_atomic(api):
    key = create(api)
    assert change(api, key, "open", "draft").status_code == 200
    before = counts(api)
    assert change(api, key, "comment", "draft", "stale").status_code == 409
    assert change(api, key, "open", "open").status_code == 409
    assert change(api, key, "comment", "open", "").status_code == 409
    assert counts(api) == before


def test_unknown_record(api):
    assert change(api, str(uuid4()), "open", "draft").status_code == 404


@pytest.mark.parametrize("headers,status", [
    ({}, 401), ({"Authorization": "Bearer wrong"}, 401),
    ({**HEADERS, "Origin": "http://localhost"}, 403),
    ({**HEADERS, "Host": "example.invalid"}, 400),
])
def test_http_boundary_before_writes(api, headers, status):
    assert post(api, "/records", DRAFT, headers).status_code == status
    assert counts(api) == (0, 0, 0)


@pytest.mark.parametrize("reason", ["read-only", "stop", "agent", "area", "pending"])
def test_unavailable_or_read_only_cannot_write(api, reason):
    _, root, manager, owner, _ = api
    if reason == "read-only":
        app.state.core.guardian = open_guardian(owner.path.parent, Policy(allowed=frozenset({READ_ACTION})))
    elif reason == "stop":
        owner.set_stopped(True)
    elif reason in {"agent", "area"}:
        AgentControls(root / "nexus.db").set(reason, "developer" if reason == "agent" else "coding", False)
    else:
        (manager / "pending-install.json").touch()
    assert post(api, "/records", DRAFT).status_code == 403
    assert counts(api) == (0, 0, 0)


def test_metadata_policy_cannot_execute(api):
    with pytest.raises(PermissionError):
        with managed_operation(api[1], api[4]):
            pytest.fail("metadata policy admitted execution")
    assert create(api)


@pytest.mark.parametrize("limit", ["MAX_RECORDS", "MAX_EVENTS"])
def test_capacity_no_partial_write(api, monkeypatch, limit):
    monkeypatch.setattr(developer_api, limit, 1)
    create(api)
    assert post(api, "/records", DRAFT).status_code == 409
    assert counts(api) == (1, 1, 0)


def test_failure_after_insert_rolls_back_both_rows(api, monkeypatch):
    real = DeveloperStore.create_in
    def fail(db, *args):
        real(db, *args)
        raise ValueError("Injected failure")
    monkeypatch.setattr(DeveloperStore, "create_in", staticmethod(fail))
    assert post(api, "/records", DRAFT).status_code == 409
    assert counts(api) == (0, 0, 0)


def test_revocation_detected_before_commit_rolls_back(api, monkeypatch):
    real = DeveloperStore.create_in
    # Simulate invalidated managed selection while a short write transaction
    # is open. Do not call set_stopped while holding the Guardian lease.
    def invalidate(db, *args):
        key = real(db, *args)
        (api[2] / "pending-install.json").touch()
        return key
    monkeypatch.setattr(DeveloperStore, "create_in", staticmethod(invalidate))
    assert post(api, "/records", DRAFT).status_code == 403
    assert counts(api) == (0, 0, 0)


def test_short_concurrent_reader_does_not_lose_record(api, monkeypatch):
    """Reproduce rollback-journal commit contention without replaying a write."""
    from threading import Event, Thread
    ready, inserted, done = Event(), Event(), Event()
    errors = []
    calls = []
    original = DeveloperStore.create_in

    def reader():
        try:
            with closing(sqlite3.connect(api[1] / "nexus.db")) as db:
                assert db.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
                db.execute("BEGIN")
                db.execute("SELECT COUNT(*) FROM developer_records").fetchone()
                ready.set()
                if not inserted.wait(5):
                    raise RuntimeError("Writer did not reach insert")
                # Outlast the previous 150 ms busy timeout, but release well
                # within the new bounded wait. No retry of create_in.
                done.wait(0.30)
        except Exception as error:
            errors.append(error)
            ready.set()

    def observed(db, *args):
        calls.append(1)
        key = original(db, *args)
        inserted.set()
        return key

    monkeypatch.setattr(DeveloperStore, "create_in", staticmethod(observed))
    worker = Thread(target=reader)
    worker.start()
    try:
        assert ready.wait(5) and not errors
        result = post(api, "/records", DRAFT)
        assert result.status_code == 201, result.text
        assert calls == [1]
        assert counts(api) == (1, 1, 0)
    finally:
        done.set()
        inserted.set()
        worker.join(5)
    assert not worker.is_alive() and not errors


def test_busy_write_is_unconfirmed_without_retry_or_partial_record(api, monkeypatch, caplog):
    monkeypatch.setattr(developer_api, "DATA_BUSY_TIMEOUT", 0.05)
    with closing(sqlite3.connect(api[1] / "nexus.db")) as blocker:
        blocker.execute("BEGIN IMMEDIATE")
        result = post(api, "/records", DRAFT)
        assert result.status_code == 503
        assert result.json()["detail"] == "Developer write unconfirmed; refresh records"
        assert counts(api) == (0, 0, 0)
    assert "operation=write phase=begin-write" in caplog.text
    assert "sqlite_code=5" in caplog.text
    assert DRAFT["title"] not in caplog.text
    assert create(api)


def test_read_failure_logs_only_fixed_diagnostic_metadata(api, monkeypatch, caplog):
    def fail(*args):
        raise sqlite3.OperationalError("private-path secret-token")
    monkeypatch.setattr(developer_api, "page", fail)
    result = api[0].get(PREFIX + "/records", headers=HEADERS)
    assert result.status_code == 503
    assert "operation=read phase=read-query" in caplog.text
    assert "private-path" not in caplog.text and "secret-token" not in caplog.text
