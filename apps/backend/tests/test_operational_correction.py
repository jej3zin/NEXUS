from dataclasses import replace
from pathlib import Path
from threading import RLock

import pytest
from fastapi.testclient import TestClient
from nexus.autonomy_preview import AutonomyPreview
from nexus.guardian import Policy
from nexus.main import app
from nexus.operational_correction import prepare_corrections, OBJECTIVES
from nexus.operational_monitor import OperationalMonitor, Sample, MIB
from nexus.operational_reproduction import replay


def report(signal):
    return {"state": "needs_review", "findings": [
        {"signal": signal, "priority": "investigate", "evidence": {"sample_count": 3}}]}


@pytest.mark.parametrize("signal", sorted(OBJECTIVES))
def test_plan_reuses_review_contract_and_blocks_execution(signal):
    result = prepare_corrections(report(signal), {signal: replay(signal)}, "session", "1.0.0")
    row = result["items"][0]
    assert row["state"] == "awaiting_real_reproduction"
    assert row["synthetic_detector_passed"]
    assert row["review"]["status"] == "needs_review"
    assert AutonomyPreview.model_validate(row["preview"]).budget_minutes == 45
    assert not row["patch_prepared"] and not row["correction_validated"]
    assert not result["approval_recorded"] and not result["execution_allowed"]
    assert "isolated_validation" in row["required_gates"]


def test_missing_failed_or_incomplete_replay_never_advances():
    for reproduction in ({}, {"disk_low": {"state": "failed"}}, {"disk_low": {"state": "passed"}}):
        row = prepare_corrections(report("disk_low"), reproduction, "s", "1.0.0")["items"][0]
        assert row["state"] == "detector_check_required"
        assert not row["synthetic_detector_passed"]


def test_evidence_fingerprint_changes_with_session_and_metrics():
    def digest(observation, session):
        return prepare_corrections(observation, {}, session, "1.0.0")["items"][0]["evidence_sha256"]
    observation = report("disk_low")
    first = digest(observation, "a")
    assert first == digest(observation, "a")
    assert first != digest(observation, "b")
    observation["findings"][0]["evidence"]["sample_count"] = 4
    assert first != digest(observation, "a")


def test_unknown_signal_and_inactive_state_do_not_create_plans():
    assert not prepare_corrections(report("arbitrary"), {}, "s", None)["items"]
    for state in ("stale", "disabled", "paused", "warming_up", "unavailable", "observing"):
        assert not prepare_corrections(dict(report("disk_low"), state=state), {}, "s", None)["items"]


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 0
        self.policy = Policy(allowed=frozenset({"resources.read", "linux.diagnostics.read"}))
        self.stopped = False

    def status(self):
        return {"stopped": self.stopped}


def test_current_monitor_proposes_and_discards_after_revocation():
    guardian = Guardian()
    clock = [0]
    sample = Sample(0, 1, 10, 100*MIB, 10, 8*1024*MIB, 8*1024*MIB,
                    0, 100*MIB, 4*1024*MIB, None, "ok")
    monitor = OperationalMonitor(Path("unused"), guardian, lambda: [],
        collector=lambda *args: replace(sample, at=clock[0]), clock=lambda: clock[0])
    for i in range(3):
        clock[0] = i*60
        monitor.tick()
    assert monitor.correction_report()["items"][0]["signal"] == "disk_low"
    guardian.epoch += 1
    assert monitor.correction_report()["items"] == []


def test_endpoint_requires_authentication_and_respects_private_stop(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "private")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        url = "/api/v1/resources/operational-corrections"
        assert client.get(url).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        result = client.get(url).json()
        assert result["state"] == "disabled" and not result["items"]
        assert not result["execution_allowed"]
        app.state.core.guardian.set_stopped(True)
        assert client.get(url).status_code == 403
