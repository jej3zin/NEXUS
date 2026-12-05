#!/usr/bin/env python3
"""Trusted probe run inside an isolated namespace with a read-only package."""
from contextlib import closing
import sqlite3
import stat
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


def prepare_layout(directory, sha, *, restored=None):
    """Build only a disposable managed identity, not a release attestation."""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid release SHA")
    directory = Path(directory)
    managed = directory / "nexus/managed"
    state = managed / "state" / sha
    foundation = state / "nexus/foundation"
    release_marker = managed / "releases" / sha
    security = directory / "nexus/security"
    for path in (managed.parent, managed, managed/"state", state, foundation.parent,
                 foundation, managed/"releases", release_marker, security):
        path.mkdir(mode=0o700)
    (managed/"current").symlink_to("releases/"+sha)
    approval = release_marker/"approved-release"
    approval.write_text(sha+"\n")
    approval.chmod(0o600)
    if restored is not None:
        # /data is an already disposable copy prepared by the sandbox caller.
        # Copy only SQLite application data; never copy a security store/token.
        source = Path(restored)/"nexus/foundation/nexus.db"
        info = source.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise PermissionError("Unsafe restored database")
        target = foundation/"nexus.db"
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True, timeout=2)) as src:
            with closing(sqlite3.connect(target)) as dst:
                src.backup(dst, pages=128)
        target.chmod(0o600)
    return state, security


def provision_probe(python, backend, state, security, env):
    # Candidate modules execute only within the already isolated probe guest.
    # A synthetic approved-release marker merely exercises startup layout;
    # the outside trusted controller still verifies the actual package digest.
    script = (
        "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
        "from nexus.schema import initialize_schema; "
        "from nexus.guardian_storage import provision_guardian; "
        "from nexus.guardian import Policy; "
        "p=Path(sys.argv[2])/'nexus/foundation/nexus.db'; initialize_schema(p); "
        "provision_guardian(Path(sys.argv[3]),p,Policy(allowed=frozenset({'guardian.stop','guardian.resume'})),confirmed_quiesced=True)"
    )
    subprocess.run([str(python), "-I", "-B", "-c", script, str(backend),
                    str(state), str(security)], env=env, check=True, timeout=30,
                   stdin=subprocess.DEVNULL)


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
    os.umask(0o077)
    restored = Path("/data") if sys.argv[2:] else None
    with tempfile.TemporaryDirectory(prefix="nexus-package-", dir=restored) as directory:
        state, security = prepare_layout(directory, sha, restored=restored)
        env = dict(os.environ, XDG_DATA_HOME=str(state), NEXUS_MANAGED_RELEASE=sha,
                   NEXUS_GUARDIAN_ROOT=str(security), NEXUS_SESSION_MODE="offline",
                   NEXUS_GITHUB_AUTH="0", OLLAMA_NO_CLOUD="1")
        for key in ("NEXUS_PROFILE_LAUNCHER", "NEXUS_PROFILE_DESKTOP"):
            env.pop(key, None)
        provision_probe(python, backend, state, security, env)
        process = subprocess.Popen([str(python), "-I", "-B", "-m", "uvicorn",
            "nexus.main:app", "--app-dir", str(backend), "--host", "127.0.0.1",
            "--port", "8765"], cwd=backend, env=env)
        try:
            token_path = state / "nexus/foundation/api-token"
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
                                conn.request("GET", "/api/v1/guardian/status",
                                             headers={"Authorization": "Bearer " + token})
                                guardian_response = conn.getresponse()
                                guardian_raw = guardian_response.read(4097)
                                if (guardian_response.status != 200 or len(guardian_raw) > 4096
                                        or json.loads(guardian_raw) != {"stopped": True}):
                                    raise RuntimeError("Packaged Guardian not safely stopped")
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
