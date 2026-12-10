#!/usr/bin/env python3
"""Launch a Linux Foundation backend and desktop in a separate local profile."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import re
import signal
import socket
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request

REPO = Path(__file__).resolve().parents[1]


def private_directory(path):
    path.mkdir(mode=0o700, exist_ok=True)
    meta = path.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise ValueError(f"Diretório do perfil inseguro: {path}")
    return path


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def start(profile, mode, *, packaged=False):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}", profile):
        raise ValueError("Use até 40 letras minúsculas, números, hífen ou sublinhado para o perfil.")
    backend = REPO / "apps/backend"
    if packaged:
        if mode != "offline":
            raise ValueError("Packaged G6 requires offline mode.")
        python = REPO / "runtime/python/bin/python3.12"
        binary = REPO / "apps/desktop/src-tauri/target/release/nexus-desktop"
        if Path(sys.executable).resolve(strict=True) != python:
            raise ValueError("Packaged G6 requires the packaged interpreter.")
    else:
        python = backend / ".venv/bin/python"
        binary = Path(os.environ.get("CARGO_TARGET_DIR") or REPO / "apps/desktop/src-tauri/target") / "release/nexus-desktop"
    if not all(os.access(p, os.X_OK) for p in (python, binary)):
        raise ValueError("Prepare a .venv do backend e compile o desktop Tauri em release.")
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if not base.is_absolute():
        raise ValueError("XDG_DATA_HOME deve ser absoluto.")
    base.mkdir(parents=True, exist_ok=True)
    profiles = private_directory(base / "nexus-profiles")
    with ExitStack() as stack:
        listener = stack.enter_context(socket.socket())
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 8765))
        listener.listen()
        root = (Path(stack.enter_context(TemporaryDirectory(dir=profiles))) if mode == "private"
                else private_directory(profiles / profile))
        env = dict(os.environ, NEXUS_SESSION_MODE=mode, NEXUS_GITHUB_AUTH="0")
        # A disposable or ordinary profile must never adopt a managed release
        # identity or security store inherited from its invoking shell.
        env.pop("NEXUS_GUARDIAN_ROOT", None)
        env.pop("NEXUS_MANAGED_RELEASE", None)
        # The observer validates the actual parent and its starttime before
        # inspecting a desktop sibling. No PID supplied by an API client.
        if mode != "private":
            start_ticks = int(Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19])
            env["NEXUS_PROFILE_LAUNCHER"] = f"{os.getpid()}:{start_ticks}"
            env["NEXUS_PROFILE_DESKTOP"] = str(binary.resolve())
        else:
            env.pop("NEXUS_PROFILE_LAUNCHER", None)
            env.pop("NEXUS_PROFILE_DESKTOP", None)
        for key in ("DATA", "CONFIG", "STATE", "CACHE"):
            env[f"XDG_{key}_HOME"] = str(private_directory(root / key.lower()))
        # Keep the original checkout invocation; relocated packages use an
        # isolated interpreter and explicit import directory, with no bytecode writes.
        command = ([python, "-I", "-B", "-m", "uvicorn", "nexus.main:app", "--app-dir", str(backend)]
                   if packaged else [python, "-m", "uvicorn", "nexus.main:app"])
        api = subprocess.Popen([*command, "--fd", str(listener.fileno()),
                                "--log-level", "debug" if mode == "development" else "info"],
                               cwd=backend, env=env, pass_fds=(listener.fileno(),))
        stack.callback(stop, api)
        listener.close()
        token = root / "data/nexus/foundation/api-token"
        opener = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and api.poll() is None:
            try:
                req = Request("http://127.0.0.1:8765/health", headers={"Authorization": "Bearer " + token.read_text().strip()})
                with opener.open(req, timeout=1) as response:
                    if response.status == 200:
                        break
            except (OSError, URLError):
                time.sleep(0.1)
        else:
            raise RuntimeError("A API do perfil não iniciou.")
        desktop = subprocess.Popen([binary.resolve()], env=env)
        stack.callback(stop, desktop)
        while desktop.poll() is None:
            if api.poll() is not None:
                raise RuntimeError("A API do perfil encerrou.")
            time.sleep(0.2)
        return desktop.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    parser.add_argument("--mode", choices=("economy", "balanced", "performance", "offline", "private", "development"), default="balanced")
    parser.add_argument("--packaged", action="store_true", help="Use only the relocated release runtime in offline mode")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        sys.exit(start(args.profile, args.mode, packaged=args.packaged))
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, f"NEXUS: {exc}\n")
