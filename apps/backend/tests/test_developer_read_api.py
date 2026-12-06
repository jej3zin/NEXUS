"""Real local HTTP middleware, managed admission and read-only Developer evidence."""
from contextlib import closing
import hashlib
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from nexus import developer_api
from nexus.agent_controls import AgentControls
from nexus.developer import DeveloperStore
from nexus.developer_access import ACTION, READ_ACTION, managed_operation
from nexus.guardian import Policy, RuntimeGuardian
from nexus.guardian_storage import open_guardian
from nexus.main import app
from test_developer_access import profile

TOKEN = "a"*64
HEADERS = {"Authorization": "Bearer " + TOKEN}
PREFIX = "/api/v1/developer"


@pytest.fixture
def api(profile, monkeypatch):
    root, manager, owner, _ = profile
    db = root / "nexus.db"
    guardian = open_guardian(owner.path.parent, Policy(allowed=frozenset({READ_ACTION})))
    monkeypatch.setattr(app.state, "db", db, raising=False)
    monkeypatch.setattr(app.state, "core", SimpleNamespace(guardian=guardian), raising=False)
    monkeypatch.setattr(app.state, "token", TOKEN, raising=False)
    client = TestClient(app, base_url="http://localhost")
    store = DeveloperStore(db)
    key = store.create("review", "Fixture review", "Reviewed source")
    store.bind_review(key, "fixture", "b"*40, "c"*40)
    store.change(key, "open", "")
    run = store.begin_test_run("fixture", "c"*40)
    store.finish_test_run(run, "passed", 12, 0, "fixture result\n")
    return client, root, manager, owner, guardian, store, key, run


def get(api, path, **kwargs):
    return api[0].get(PREFIX + path, headers=HEADERS, **kwargs)


def test_records_and_history_are_read_only(api):
    _, root, _, _, guardian, _, key, _ = api
    before = (root / "nexus.db").read_bytes()
    records = get(api, "/records")
    assert records.status_code == 200
    assert records.headers["cache-control"] == "no-store"
    result = records.json()
    assert result["authorization_to_execute"] is False
    assert result["items"][0]["id"] == key
    assert result["items"][0]["state"] == "open"
    assert result["items"][0]["workspace"] == "fixture"
    assert result["items"][0]["base_sha"] == "b"*40
    assert result["items"][0]["head_sha"] == "c"*40
    history = get(api, f"/records/{key}/history")
    assert history.status_code == 200 and len(history.json()["items"]) == 3
    assert (root / "nexus.db").read_bytes() == before
    assert not guardian.approvals


def test_run_list_omits_logs_and_detail_checks_digest(api):
    run = api[-1]
    listing = get(api, "/runs").json()
    assert listing["items"][0]["id"] == run
    assert "log" not in listing["items"][0]
    detail = get(api, f"/runs/{run}")
    assert detail.status_code == 200
    assert detail.headers["cache-control"] == "no-store"
    data = detail.json()
    assert data["log"] == "fixture result\n"
    assert data["log_sha256"] == hashlib.sha256(data["log"].encode()).hexdigest()
    assert data["log_integrity_verified"] is True
    assert data["authorization_to_execute"] is False


def test_running_record_does_not_certify_log(api):
    run = api[-3].begin_test_run("fixture", "c"*40)
    data = get(api, f"/runs/{run}").json()
    assert data["state"] == "running"
    assert data["log"] is None and data["log_integrity_verified"] is False


@pytest.mark.parametrize("path", ["/records", "/runs"])
def test_pagination(api, path):
    store = api[-3]
    store.create("issue", "Another record", "Fixture")
    store.begin_test_run("fixture", "c"*40)
    first = get(api, path, params={"limit": 1}).json()
    second = get(api, path, params={"limit": 1, "offset": 1}).json()
    assert first["has_more"] is True and second["has_more"] is False
    assert first["items"][0]["id"] != second["items"][0]["id"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"offset": 10001}])
def test_pagination_bounds(api, params):
    assert get(api, "/records", params=params).status_code == 422


@pytest.mark.parametrize("path", ["/records/{key}/history", "/runs/{key}"])
def test_unknown_identity(api, path):
    assert get(api, path.format(key=uuid4())).status_code == 404
    assert get(api, path.format(key="not-a-uuid")).status_code == 422


@pytest.mark.parametrize("headers,status", [
    ({}, 401), ({"Authorization": "Bearer wrong"}, 401),
    ({**HEADERS, "Origin": "http://localhost"}, 403),
    ({**HEADERS, "Host": "example.invalid"}, 400),
])
def test_existing_native_http_boundary(api, headers, status):
    response = api[0].get(PREFIX + "/records", headers=headers)
    assert response.status_code == status
    assert "Fixture review" not in response.text


@pytest.mark.parametrize("change", ["stop", "agent", "area", "pending", "legacy", "policy"])
def test_read_admission_denies_unavailable_or_unauthorized(api, monkeypatch, change):
    _, root, manager, owner, _, _, _, _ = api
    if change == "stop":
        owner.set_stopped(True)
    elif change in {"agent", "area"}:
        AgentControls(root / "nexus.db").set(change, "developer" if change == "agent" else "coding", False)
    elif change == "pending":
        (manager / "pending-install.json").touch()
    elif change == "legacy":
        app.state.core.guardian = RuntimeGuardian(root / "nexus.db", Policy(allowed=frozenset({READ_ACTION})))
    else:
        app.state.core.guardian = open_guardian(owner.path.parent, Policy(allowed=frozenset({ACTION})))
    response = get(api, "/records")
    assert response.status_code == 403
    assert "Fixture review" not in response.text


def test_read_policy_does_not_admit_execution(api):
    _, root, _, _, guardian, _, _, _ = api
    with pytest.raises(PermissionError):
        with managed_operation(root, guardian):
            pytest.fail("read policy admitted execution")
    assert get(api, "/records").status_code == 200


def test_revocation_during_query_does_not_return_data(api, monkeypatch):
    real = developer_api.page
    def revoke(*args):
        result = real(*args)
        api[3].set_stopped(True)
        api[3].set_stopped(False)
        return result
    monkeypatch.setattr(developer_api, "page", revoke)
    result = get(api, "/records")
    assert result.status_code == 403
    assert "Fixture review" not in result.text


def test_tampered_log_never_returns_as_verified(api):
    with closing(sqlite3.connect(api[1] / "nexus.db")) as db, db:
        db.execute("UPDATE developer_runs SET log=? WHERE id=?", ("changed", api[-1]))
    response = get(api, f"/runs/{api[-1]}")
    assert response.status_code == 503
    assert "changed" not in response.text


@pytest.mark.parametrize("path", ["/records", "/execute", "/native-review", "/conflict-resolve"])
def test_no_write_or_approval_routes(api, path):
    response = api[0].post(PREFIX + path, headers=HEADERS, json={"confirmed": True})
    assert response.status_code in ({422} if path == "/records" else {404, 405})
    assert not api[4].approvals
