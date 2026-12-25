import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import httpx

def test_live_http(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, XDG_DATA_HOME=str(tmp_path))
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "nexus.main:app", "--host", "127.0.0.1", "--port", str(port)], env=env, cwd=Path(__file__).resolve().parents[1])
    try:
        with httpx.Client(trust_env=False, timeout=1) as client:
            url = f"http://127.0.0.1:{port}/health"
            for _ in range(100):
                if process.poll() is not None:
                    raise AssertionError("Backend exited")
                try:
                    response = client.get(url)
                    assert response.status_code == 401
                    client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
                    response = client.get(url)
                    break
                except httpx.TransportError:
                    time.sleep(0.1)
            else:
                raise AssertionError("Backend not ready")
            assert response.json() == {"status": "ok", "version": "1.1.0", "database": "ok"}
            assert client.get(url, headers={"Origin": "https://example.org"}).status_code == 403

            diagnostics_url = f"http://127.0.0.1:{port}/api/v1/resources/linux-diagnostics"
            assert client.get(diagnostics_url, headers={"Authorization": ""}).status_code == 401
            diagnostics = client.get(diagnostics_url)
            assert diagnostics.status_code == 200
            assert diagnostics.json()["backend_pid"] == process.pid
            assert diagnostics.json()["data"] == {"database": True, "vault": False}
            assert str(tmp_path) not in diagnostics.text
            assert client.post(f"http://127.0.0.1:{port}/api/v1/guardian/stop").status_code == 200
            assert client.get(diagnostics_url).status_code == 403
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
