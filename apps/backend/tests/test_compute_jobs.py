from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from nexus.compute_worker import run_job
from nexus.main import app
from nexus import resources


def test_compute_api_local_receipt_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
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
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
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


@pytest.mark.parametrize("reason", ["generation_busy", "insufficient_ram"])
def test_local_compute_rejects_before_start_under_resource_pressure(tmp_path, monkeypatch, reason):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    from nexus import compute_api, intelligence
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    assert compute_api.generation is intelligence.generation
    launches=[]
    original=compute_api.command
    def command(*args):
        launches.append(True)
        return original(*args)
    monkeypatch.setattr(compute_api,"command",command)
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        body={"id":str(uuid4()),"peer":"local","confirmed":True}
        if reason=="generation_busy":
            client.portal.call(intelligence.generation.acquire)
            try:
                assert client.post("/api/v1/compute/jobs",json=body).status_code==409
                assert intelligence.generation.locked()
            finally:
                client.portal.call(intelligence.generation.release)
        else:
            def insufficient(root):
                raise RuntimeError("Insufficient RAM")
            with monkeypatch.context() as patch:
                patch.setattr(compute_api,"admit",insufficient)
                assert client.post("/api/v1/compute/jobs",json=body).status_code==503
        assert launches==[]
        assert not intelligence.generation.locked()
        assert not app.state.compute_jobs
        assert client.post("/api/v1/compute/jobs",json=body).status_code==200
        assert launches==[True]
        assert not intelligence.generation.locked()


def test_local_compute_holds_generation_slot_until_cancel_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    import sys
    import time
    from concurrent.futures import ThreadPoolExecutor
    from nexus import compute_api, intelligence
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    marker=tmp_path/"started"
    program="import sys,time,pathlib;sys.stdin.readline();pathlib.Path(sys.argv[1]).touch();time.sleep(5)"
    monkeypatch.setattr(compute_api,"command",lambda *_:[sys.executable,"-c",program,str(marker)])
    with TestClient(app,base_url="http://127.0.0.1") as client, ThreadPoolExecutor() as executor:
        client.headers["Authorization"]="Bearer "+app.state.token
        body={"id":str(uuid4()),"peer":"local","confirmed":True}
        route="/api/v1/compute/jobs"
        pending=executor.submit(client.post,route,json=body)
        try:
            deadline=time.monotonic()+3
            while not marker.exists() and time.monotonic()<deadline:
                time.sleep(.01)
            assert marker.exists()
            assert intelligence.generation.locked()
            assert client.post(route,json={**body,"id":str(uuid4())}).status_code==409
            assert client.post(f"{route}/{body['id']}/cancel").json()["requested"]
            assert pending.result(timeout=3).status_code==409
            assert not intelligence.generation.locked()
            assert not app.state.compute_jobs
        finally:
            if not pending.done():
                client.post(f"{route}/{body['id']}/cancel")


def test_local_compute_releases_generation_slot_on_channel_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(resources, "snapshot", lambda _: {"ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}, "effective_ram": {"total": 4 * 1024**3, "available": 3 * 1024**3}})
    from nexus import compute_api, intelligence
    monkeypatch.setenv("XDG_DATA_HOME",str(tmp_path))
    def unavailable():
        raise OSError("No descriptors")
    with TestClient(app,base_url="http://127.0.0.1") as client:
        client.headers["Authorization"]="Bearer "+app.state.token
        body={"id":str(uuid4()),"peer":"local","confirmed":True}
        with monkeypatch.context() as patch:
            # Replace the module-local binding, not socket.socketpair globally.
            from types import SimpleNamespace
            patch.setattr(compute_api,"socket",SimpleNamespace(socketpair=unavailable))
            assert client.post("/api/v1/compute/jobs",json=body).status_code==503
        assert not intelligence.generation.locked()
        assert not app.state.compute_jobs
        assert client.post("/api/v1/compute/jobs",json=body).status_code==200

def test_real_local_worker_does_not_write_bytecode_into_release(tmp_path, monkeypatch):
    import json
    import os
    import select
    import shutil
    import subprocess
    from pathlib import Path
    from nexus import compute_api

    # Simulate a clean, writable exported source tree, not a read-only
    # sandbox that would conceal a missing interpreter flag.
    release = tmp_path / "release"
    package = release / "nexus"
    package.mkdir(parents=True)
    source = Path(compute_api.__file__).parent
    for name in ("__init__.py", "compute_worker.py", "local_credentials.py"):
        shutil.copyfile(source / name, package / name)
    before = {p.relative_to(release): p.read_bytes() if p.is_file() else None
              for p in release.rglob("*")}
    for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    job = str(uuid4())
    argv = compute_api.command(tmp_path, "local", {})
    assert "-B" in argv[1:argv.index("-m")]
    with subprocess.Popen(argv, cwd=release, env=dict(os.environ),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as worker:
        try:
            worker.stdin.write((json.dumps({"protocol": "sha256-v1", "id": job}) + "\n").encode())
            worker.stdin.flush()
            assert select.select([worker.stdout], [], [], 10)[0]
            result = json.loads(worker.stdout.readline())
            assert result["id"] == job
            assert result["elapsed_ns"] > 0
            assert worker.wait(timeout=5) == 0
        finally:
            if worker.poll() is None:
                worker.kill()
                worker.wait(timeout=5)
    after = {p.relative_to(release): p.read_bytes() if p.is_file() else None
             for p in release.rglob("*")}
    assert after == before
    assert (tmp_path / "data/nexus/foundation/compute-receipts.sqlite3").is_file()

