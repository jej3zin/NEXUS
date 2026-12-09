"""Read-only G6 metadata API with actual managed admission and ledger fixtures."""
import json

import pytest

from nexus.agent_controls import AgentControls
from nexus.developer_endurance import EndurancePlan, validate_completion
from nexus.developer_endurance_ledger import record_intent, record_completion
from test_developer_records_api import api, HEADERS, PREFIX
from test_developer_access import profile

RUN = "d"*32
PLAN = EndurancePlan("a"*40, "b"*64, "c"*64, "pilot")


@pytest.fixture
def ledger(api):
    _, _, managed, _, _ = api
    directory = managed/"endurance/ledger"
    directory.mkdir(parents=True, mode=0o700)
    directory.parent.chmod(0o700)
    record_intent(managed, RUN, PLAN)
    return managed


def detail(api, key=RUN, headers=HEADERS):
    return api[0].get(PREFIX+"/endurance/runs/"+key, headers=headers)


def test_intent_is_not_live_status(api, ledger):
    reply = detail(api)
    assert reply.status_code == 200
    assert reply.headers["cache-control"] == "no-store"
    data = reply.json()
    assert data["run_id"] == RUN
    assert data["release_sha"] == PLAN.release_sha
    assert data["state"] == "outcome_unrecorded"
    assert data["evidence"] is None
    assert data["live_status_verified"] is False
    assert data["authorization_to_execute"] is False
    assert data["integration_allowed"] is False
    assert not api[4].approvals


def complete(managed):
    result = validate_completion(
        PLAN, run_id=RUN, observed_scope=PLAN.scope(), elapsed_seconds=192.648,
        rounds=3, samples=43, exact_matches=9, pass_event=PLAN.pass_event,
        exit_code=0, continuous=True, cleanup_verified=True, integrity_verified=True)
    return record_completion(managed, RUN, result)


def test_completed_summary_read_only(api, ledger):
    terminal = complete(ledger)
    reply = detail(api)
    assert reply.status_code == 200
    data = reply.json()
    assert data["state"] == "completed"
    assert data["evidence"] == terminal["evidence"]
    assert data["evidence_sha256"] == terminal["evidence_sha256"]
    assert data["authorization_to_execute"] is False
    assert data["integration_allowed"] is False
    assert data["live_status_verified"] is False
    assert "plan" not in data
    assert not api[4].approvals


def test_tampered_summary_not_disclosed(api, ledger):
    complete(ledger)
    path = ledger/"endurance/ledger"/(RUN+".terminal.json")
    row = json.loads(path.read_text())
    row["evidence"]["samples"] += 1
    path.write_text(json.dumps(row))
    reply = detail(api)
    assert reply.status_code == 403
    assert "evidence" not in reply.json()


@pytest.mark.parametrize("headers,code", [
    ({}, 401), ({"Authorization": "Bearer wrong"}, 401),
    ({**HEADERS, "Origin": "http://localhost"}, 403),
])
def test_authentication_boundary(api, ledger, headers, code):
    assert detail(api, headers=headers).status_code == code


@pytest.mark.parametrize("reason", ["stop", "developer_disabled", "pending_install"])
def test_read_admission_revoked(api, ledger, reason):
    _, root, managed, owner, _ = api
    if reason == "stop":
        owner.set_stopped(True)
    elif reason == "developer_disabled":
        AgentControls(root/"nexus.db").set("agent", "developer", False)
    else:
        (managed/"pending-install.json").touch()
    assert detail(api).status_code == 403


def test_unknown_run_and_invalid_identifier(api, ledger):
    assert detail(api, "e"*32).status_code == 404
    assert detail(api, "not-a-run").status_code == 422


def test_no_execution_endpoint(api, ledger):
    client = api[0]
    before = sorted(p.name for p in (ledger/"endurance/ledger").iterdir())
    for suffix in ("/endurance/runs/"+RUN, "/endurance/start", "/endurance/recover"):
        reply = client.post(PREFIX+suffix, headers=HEADERS, json={"confirmed": True})
        assert reply.status_code in (404, 405)
    assert sorted(p.name for p in (ledger/"endurance/ledger").iterdir()) == before
    assert not api[4].approvals


def test_recent_history_read_only(api, ledger):
    reply = api[0].get(PREFIX+"/endurance/runs", headers=HEADERS)
    assert reply.status_code == 200
    assert reply.headers["cache-control"] == "no-store"
    page = reply.json()
    assert page["items"] == [detail(api).json()]
    assert page["has_more"] is False
    assert page["authorization_to_execute"] is False
    assert page["integration_allowed"] is False
    assert page["live_status_verified"] is False
    assert not api[4].approvals


def test_history_denied_or_unavailable_not_empty(api, ledger):
    client = api[0]
    path = PREFIX+"/endurance/runs"
    assert client.get(path).status_code == 401
    (ledger/"endurance/ledger"/(RUN+".intent.json")).unlink()
    assert client.get(path, headers=HEADERS).json()["items"] == []
    (ledger/"endurance/ledger").rmdir()
    assert client.get(path, headers=HEADERS).status_code == 503
    api[3].set_stopped(True)
    assert client.get(path, headers=HEADERS).status_code == 403


def test_reservation_observation_is_read_only(api, ledger):
    from nexus.inference_reservation import endurance_reservation, MARKER, LOCK
    path = PREFIX+"/endurance/reservation"
    client = api[0]
    assert client.get(path).status_code == 401
    initial = client.get(path, headers=HEADERS)
    assert initial.status_code == 200
    assert initial.headers["cache-control"] == "no-store"
    assert initial.json() == {
        "state": "no_marker_observed", "run_id": None, "live_status_verified": False,
        "intervention_required": None, "authorization_to_execute": False,
        "integration_allowed": False,
    }
    assert not (ledger/LOCK).exists()
    with endurance_reservation(ledger, RUN):
        busy = client.get(path, headers=HEADERS)
        assert busy.status_code == 200
        assert busy.json()["state"] == "lease_busy"
    pending = client.get(path, headers=HEADERS)
    assert pending.status_code == 200
    assert pending.json()["state"] == "recovery_pending"
    assert pending.json()["run_id"] == RUN
    assert pending.json()["intervention_required"] is None
    assert (ledger/MARKER).read_text() == RUN+"\n"
    api[3].set_stopped(True)
    assert client.get(path, headers=HEADERS).status_code == 403
    assert (ledger/MARKER).exists()
