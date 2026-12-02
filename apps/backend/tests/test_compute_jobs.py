from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from nexus.compute_worker import run_job
from nexus.main import app


def test_compute_api_local_receipt_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        route = "/api/v1/compute/jobs"
        job = {"id": str(uuid4()), "peer": "local", "confirmed": True}
        assert client.post(route, json=job).status_code == 401
        client.headers["Authorization"] = "Bearer " + app.state.token
        assert client.post(route, json={**job, "confirmed":False}).status_code == 403
        assert client.post(route, json={**job, "peer":"unregistered"}).status_code == 404
        assert client.post(route, json={**job, "command":"whoami"}).status_code == 422
        receipt = client.post(route, json=job)
        assert receipt.status_code == 200, receipt.text
        assert receipt.json()["bytes"] == 16 * 1024 * 1024
        assert receipt.json() == client.post(route, json=job).json()
        client.post("/api/v1/guardian/stop")
        assert client.post(route, json=job).status_code == 403


def test_worker_records_interruption_before_retry_and_enforces_quota(tmp_path):
    key = str(uuid4())
    with pytest.raises(ValueError, match="interrupted"):
        run_job(tmp_path, key, lambda: True)
    with pytest.raises(ValueError, match="interrupted"):
        run_job(tmp_path, key, lambda: False)
    for _ in range(11):
        with pytest.raises(ValueError, match="interrupted"):
            run_job(tmp_path, str(uuid4()), lambda: True)
    with pytest.raises(ValueError, match="quota"):
        run_job(tmp_path, str(uuid4()), lambda: False)


def test_offline_denies_enrolled_peer(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("NEXUS_SESSION_MODE", "offline")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        (app.state.db.parent/"compute-peers.json").write_text('{"lab":{"host":"localhost","user":"worker","port":22}}')
        assert client.get("/api/v1/compute/peers").json()["peers"] == ["local","lab"]
        job = {"id":str(uuid4()),"peer":"lab","confirmed":True}
        assert client.post("/api/v1/compute/jobs", json=job).status_code == 403


@pytest.mark.parametrize("operation", ["cancel", "stop", "remove"])
def test_inflight_revocation_and_slot_release(tmp_path, monkeypatch, operation):
    import sys
    import time
    from concurrent.futures import ThreadPoolExecutor
    from nexus import compute_api

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    marker = tmp_path / "started"
    # Stand in for a connected worker awaiting completion; leave the real
    # guardian, process lifecycle, API and cancellation checks in place.
    program = "import sys,time,pathlib;sys.stdin.readline();pathlib.Path(sys.argv[1]).touch();time.sleep(5)"
    monkeypatch.setattr(compute_api, "command", lambda *_: [sys.executable, "-c", program, str(marker)])
    with TestClient(app, base_url="http://127.0.0.1") as client, ThreadPoolExecutor() as executor:
        client.headers["Authorization"] = "Bearer " + app.state.token
        config = app.state.db.parent/"compute-peers.json"
        config.write_text('{"lab":{"host":"localhost","user":"worker","port":22}}')
        job = {"id":str(uuid4()),"peer":"lab","confirmed":True}
        url = "/api/v1/compute/jobs"
        pending = executor.submit(client.post, url, json=job)
        deadline = time.monotonic() + 3
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        assert marker.exists()
        assert client.post(url, json=job).status_code == 409
        if operation == "cancel":
            assert client.post(f"{url}/{job['id']}/cancel").json()["requested"]
        elif operation == "stop":
            assert client.post("/api/v1/guardian/stop").status_code == 200
            assert client.post("/api/v1/guardian/resume").status_code == 200
        else:
            config.write_text("{}")
        assert pending.result(timeout=3).status_code == 409
        assert not app.state.compute_jobs


def test_noisy_peer_cannot_hold_slot_or_supply_unbounded_result(tmp_path, monkeypatch):
    import sys
    from nexus import compute_api
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    original = compute_api.command
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + app.state.token
        monkeypatch.setattr(compute_api, "command", lambda *_: [
            sys.executable, "-c", "import sys;sys.stdin.readline();sys.stdout.buffer.write(b'x'*1000000)"])
        body = {"id":str(uuid4()),"peer":"local","confirmed":True}
        assert client.post("/api/v1/compute/jobs", json=body).status_code == 503
        monkeypatch.setattr(compute_api, "command", original)
        assert client.post("/api/v1/compute/jobs", json=body).status_code == 200
