#!/usr/bin/env python3
"""Guest-only packaged Tauri IPC probe. Run in the disposable desktop service.

The only forwarding destination is the fixture backend's Unix socket.
No host network, installed service, personal data or bearer is exposed.
"""
import asyncio
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import resource
import socket
import subprocess
import sys
from threading import Event, Thread
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

APP = "/release/apps/desktop/src-tauri/target/release/nexus-desktop"
SOCKET = "/socket/api.sock"
RECEIPT = Path("/receipt/ready.json")


async def forward(client_reader, client_writer):
    backend_writer = None
    try:
        backend_reader, backend_writer = await asyncio.open_unix_connection(SOCKET)

        async def pump(reader, writer):
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
            if writer.can_write_eof():
                writer.write_eof()

        await asyncio.gather(pump(client_reader, backend_writer),
                             pump(backend_reader, client_writer))
    except (OSError, ConnectionError):
        pass
    finally:
        for writer in (client_writer, backend_writer):
            if writer is not None:
                writer.close()
                with suppress(OSError, ConnectionError):
                    await writer.wait_closed()


def proxy(ready):
    async def serve():
        server = await asyncio.start_server(forward, "127.0.0.1", 8765, limit=65536)
        async with server:
            ready.set()
            await server.serve_forever()
    asyncio.run(serve())


def free_ports():
    with socket.socket() as first, socket.socket() as second:
        first.bind(("127.0.0.1", 0))
        second.bind(("127.0.0.1", 0))
        return first.getsockname()[1], second.getsockname()[1]


def request(port, path, body=None, *, method=None, timeout=10):
    opener = build_opener(ProxyHandler({}))
    data = None if body is None else json.dumps(body).encode()
    req = Request(f"http://127.0.0.1:{port}" + path, data=data,
                  headers={"Content-Type": "application/json"}, method=method)
    try:
        with opener.open(req, timeout=timeout) as response:
            raw = response.read(1024 * 1024 + 1)
    except HTTPError as error:
        # Expose only the bounded protocol error identifier, not an arbitrary
        # response body or environment data from the guest.
        identifier = "unknown"
        category = ""
        with error:
            raw_error = error.read(16385)
        if len(raw_error) <= 16384:
            try:
                doc = json.loads(raw_error)
                value = doc.get("value") if isinstance(doc, dict) else None
                code = value.get("error") if isinstance(value, dict) else None
                if isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9 _-]{1,80}", code):
                    identifier = code
                message = value.get("message") if isinstance(value, dict) else None
                if isinstance(message, str):
                    # Classify known failures without printing arbitrary text.
                    message = message.lower()
                    for needles, label in (
                        (("crash", "web process terminated", "webprocess terminated"), "process_crash"),
                        (("no such window", "window not found", "browsing context"), "window_unavailable"),
                        (("timeout", "timed out"), "timeout"),
                        (("javascript", "java script"), "javascript_error"),
                        (("disconnected", "connection closed"), "disconnected"),
                    ):
                        if any(needle in message for needle in needles):
                            category = " (" + label + ")"
                            break
            except (ValueError, RecursionError):
                pass
        raise RuntimeError(f"WebDriver HTTP {error.code}: {identifier}{category}") from None
    if len(raw) > 1024 * 1024:
        raise RuntimeError("Oversized WebDriver response")
    doc = json.loads(raw)
    if not isinstance(doc, dict) or "value" not in doc:
        raise RuntimeError("Invalid WebDriver response")
    value = doc["value"]
    if isinstance(value, dict) and value.get("error"):
        raise RuntimeError("WebDriver command failed: " + str(value["error"]))
    return value


def wait_status(port, process):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Native driver exited")
        try:
            request(port, "/status", timeout=1)
            return
        except OSError:
            time.sleep(0.1)
    raise TimeoutError("Native WebDriver not ready")


def check_health(port, session, sha):
    # Avoid the driver's async-script callback implementation. Start the
    # actual Tauri IPC promise once, then read its result through synchronous
    # WebDriver commands. A crashed web process must still fail the probe.
    key = "__nexus_fixture_" + uuid4().hex
    endpoint = session + "/execute/sync"
    deadline = time.monotonic() + 12
    started = request(port, endpoint, {
        "script": "const key=arguments[0]; window[key]={pending:true}; "
                  "window.__TAURI_INTERNALS__.invoke('backend_health')"
                  ".then(v=>{window[key]={health:v}})"
                  ".catch(()=>{window[key]={failed:true}}); return true;",
        "args": [key],
    }, timeout=5)
    if started is not True:
        raise RuntimeError("Native IPC dispatch not acknowledged")
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        value = request(port, endpoint, {
            "script": "const key=arguments[0]; const value=window[key]; "
                      "if(value && value.pending!==true) delete window[key]; "
                      "return value || null;",
            "args": [key],
        }, timeout=min(5, remaining))
        if time.monotonic() >= deadline:
            break
        if isinstance(value, dict) and value == {"pending": True}:
            time.sleep(0.1)
            continue
        if not isinstance(value, dict):
            raise RuntimeError("Unexpected native IPC result")
        health = value.get("health")
        if (not isinstance(health, dict) or health.get("status") != "ok"
                or health.get("database") != "ok" or health.get("release_sha") != sha):
            raise RuntimeError("Desktop IPC release identity or health mismatch")
        return health
    raise TimeoutError("Native IPC completion deadline exceeded")


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"[0-9a-f]{40}", sys.argv[1]):
        raise ValueError("Exact fixture release required")
    sha = sys.argv[1]
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    print("DESKTOP FILE SIZE LIMIT:", limits, flush=True)
    if limits != (1024**3, 1024**3):
        raise RuntimeError("Unexpected desktop fixture file size limit")
    if not Path(SOCKET).is_socket() or not RECEIPT.parent.is_dir():
        raise RuntimeError("Fixture mounts required")
    ready = Event()
    Thread(target=proxy, args=(ready,), daemon=True).start()
    if not ready.wait(5):
        raise RuntimeError("Fixture loopback bridge failed")
    port, native_port = free_ports()
    driver = subprocess.Popen(["/home/.local/bin/tauri-driver", "--port", str(port),
                               "--native-port", str(native_port)], cwd="/release/apps/desktop")
    session = None
    try:
        wait_status(native_port, driver)
        wait_status(port, driver)
        result = request(port, "/session", {
            "capabilities": {"alwaysMatch": {"browserName": "wry",
                            "tauri:options": {"application": APP}}, "firstMatch": [{}]}
        }, timeout=45)
        identifier = result["sessionId"]
        if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", identifier):
            raise RuntimeError("Invalid native session identifier")
        session = "/session/" + identifier
        request(port, session + "/timeouts", {"script": 8000, "implicit": 0, "pageLoad": 20000})
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            visible = request(port, session + "/execute/sync", {
                "script": "const el=document.querySelector('.spectral-orb'); "
                          "return Boolean(el && el.getBoundingClientRect().width>0 "
                          "&& window.__TAURI_INTERNALS__);",
                "args": [],
            })
            if visible is True:
                break
            time.sleep(0.2)
        else:
            raise TimeoutError("Native Home screen not visible")
        health = check_health(port, session, sha)
        temporary = RECEIPT.with_suffix(".tmp")
        with temporary.open("x") as stream:
            json.dump({"release_sha": sha, "home_visible": True,
                       "ipc_health": health}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, RECEIPT)
        print("MANAGED DESKTOP IPC: PASS", sha, flush=True)
        # Remain a real live desktop session until the fixture controller stops
        # the transient cgroup; a dead WebView must not count as active.
        while driver.poll() is None:
            time.sleep(2)
            check_health(port, session, sha)
        raise RuntimeError("Native driver exited during publication")
    finally:
        if session is not None:
            with suppress(OSError, RuntimeError):
                request(port, session, method="DELETE", timeout=5)
        if driver.poll() is None:
            driver.terminate()
            try:
                driver.wait(timeout=5)
            except subprocess.TimeoutExpired:
                driver.kill()
                driver.wait(timeout=5)


if __name__ == "__main__":
    main()
