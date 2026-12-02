#!/usr/bin/env python3
"""Linux Foundation launcher. Own only the processes started by this session."""
import argparse
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import stat
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "apps/backend"
DESKTOP = ROOT / "apps/desktop"
HOST = "127.0.0.1"
PORT = 8765


def reserve_port(port):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, port))
        listener.listen(128)
        return listener
    except OSError:
        listener.close()
        raise


def healthy(port, token_path):
    connection = None
    try:
        fd = os.open(token_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as token_file:
            meta = os.fstat(token_file.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                return False
            token = token_file.read(65).strip()
        if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
            return False
        connection = http.client.HTTPConnection(HOST, port, timeout=1)
        connection.request("GET", "/health", headers={"Authorization": "Bearer " + token})
        response = connection.getresponse()
        if response.status != 200:
            return False
        payload = json.loads(response.read(4096))
        return isinstance(payload, dict) and payload.get("status") == "ok" and payload.get("database") == "ok"
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        if connection is not None:
            connection.close()


def signal_group(process, sig):
    try:
        os.killpg(process.pid, sig)
        return True
    except ProcessLookupError:
        return False


def stop_group(process, timeout=8):
    if process is None:
        return
    if signal_group(process, signal.SIGTERM):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            process.poll()
            if not signal_group(process, 0):
                break
            time.sleep(0.05)
        else:
            signal_group(process, signal.SIGKILL)
    process.wait(timeout=3)


def supervise(backend_command, desktop_command, *, token_path, stop, port=PORT, ready_timeout=30):
    backend = desktop = None
    try:
        if stop.is_set():
            return 0
        # Transfer the already-bound loopback socket to Uvicorn. Never attach
        # to or terminate an existing listener, including a separately run NEXUS.
        with reserve_port(port) as listener:
            bound_port = listener.getsockname()[1]
            fd = listener.fileno()
            backend = subprocess.Popen(
                [*backend_command, "--fd", str(fd), "--timeout-graceful-shutdown", "5"],
                cwd=BACKEND, start_new_session=True, pass_fds=(fd,),
            )
        deadline = time.monotonic() + ready_timeout
        while not stop.is_set():
            if backend.poll() is not None:
                raise RuntimeError("Backend encerrou antes de ficar pronto.")
            if healthy(bound_port, token_path):
                break
            if time.monotonic() >= deadline:
                raise RuntimeError("Backend não ficou saudável dentro do prazo.")
            stop.wait(0.1)
        if stop.is_set():
            return 0
        if backend.poll() is not None:
            raise RuntimeError("Backend encerrou durante a inicialização.")
        desktop = subprocess.Popen(desktop_command, cwd=DESKTOP, start_new_session=True)
        while not stop.wait(0.1):
            backend_status = backend.poll()
            desktop_status = desktop.poll()
            if backend_status is not None:
                print("Backend encerrou; fechando o desktop.", file=sys.stderr)
                return 1
            if desktop_status is not None:
                return 0 if desktop_status == 0 else 1
        return 0
    finally:
        try:
            stop_group(desktop)
        finally:
            stop_group(backend)


def main():
    parser = argparse.ArgumentParser(description="Iniciar e encerrar o NEXUS Foundation como um aplicativo.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dev", action="store_true", help="Usar Tauri dev (dependências já instaladas).")
    mode.add_argument("--binary", type=Path, help="Caminho de um executável Tauri já compilado.")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("Este launcher é exclusivo para Linux.")
    python = BACKEND / ".venv/bin/python"
    if not python.is_file() or not os.access(python, os.X_OK):
        parser.error("Backend não instalado: execute uv sync --locked em apps/backend.")
    binary = (args.binary or DESKTOP / "src-tauri/target/release/nexus-desktop").resolve()
    if not args.dev and (not binary.is_file() or not os.access(binary, os.X_OK)):
        parser.error("Desktop não compilado: execute npm run tauri -- build --no-bundle em apps/desktop.")
    desktop = ["npm", "run", "tauri", "--", "dev"] if args.dev else [str(binary)]
    token_path = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nexus/foundation/api-token"
    stop = threading.Event()
    old = {sig: signal.signal(sig, lambda *_: stop.set()) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        return supervise([str(python), "-m", "uvicorn", "nexus.main:app"], desktop,
                         token_path=token_path, stop=stop)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"NEXUS: {error}", file=sys.stderr)
        return 1
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    sys.exit(main())
