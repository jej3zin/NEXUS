#!/usr/bin/env python3
"""Trusted probe run inside an isolated namespace with a read-only package."""
from contextlib import nullcontext
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


def main():
    sha = sys.argv[1]
    if sys.argv[2:] not in ([], ['--restored-state']):
        raise ValueError('Invalid health probe arguments')
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid release SHA")
    release = Path("/release")
    python = release / "runtime/python/bin/python3.12"
    backend = release / "apps/backend"
    # Verify relocation, imports and the actual authenticated backend startup.
    subprocess.run([str(python), "-I", "-B", "-c",
                    "import sys, pathlib, fastapi, uvicorn, httpx; "
                    "assert sys.version_info[:2] == (3,12); "
                    "assert pathlib.Path(sys.prefix) == pathlib.Path('/release/runtime/python')"],
                   check=True, timeout=15)
    data = nullcontext("/data") if sys.argv[2:] else tempfile.TemporaryDirectory(prefix="nexus-package-")
    with data as directory:
        env = dict(os.environ, XDG_DATA_HOME=directory, NEXUS_MANAGED_RELEASE=sha)
        env.pop("NEXUS_GUARDIAN_ROOT", None)
        process = subprocess.Popen([str(python), "-I", "-B", "-m", "uvicorn",
            "nexus.main:app", "--app-dir", str(backend), "--host", "127.0.0.1",
            "--port", "8765"], cwd=backend, env=env)
        try:
            token_path = Path(directory) / "nexus/foundation/api-token"
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("Packaged backend exited")
                try:
                    token = token_path.read_text().strip()
                    if not re.fullmatch(r"[0-9a-f]{64}", token):
                        raise ValueError("Invalid token")
                    conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=1)
                    try:
                        conn.request("GET", "/health", headers={"Authorization": "Bearer " + token})
                        response = conn.getresponse()
                        raw = response.read(4097)
                        if response.status == 200 and len(raw) <= 4096:
                            doc = json.loads(raw)
                            if doc.get("status") == "ok" and doc.get("database") == "ok" and doc.get("release_sha") == sha:
                                print("PACKAGED HEALTH: PASS", flush=True)
                                return
                    finally:
                        conn.close()
                except (OSError, ValueError, http.client.HTTPException):
                    pass
                time.sleep(0.2)
            raise RuntimeError("Packaged health check timed out")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


if __name__ == "__main__":
    main()
